# Special Care 360 — Deployment, Monitoring and Backup Runbook

Covers WBS 5.1 (deployment), 5.2 (hosting) and 5.4 (post-launch monitoring). This is the procedure;
production hosting has not been provisioned yet.

## 1. Components and recommended hosting
| Component | Recommended host | Why |
|---|---|---|
| Frontend (Next.js) | Cloud Run in `me-central1` (`frontend/Dockerfile`), or Vercel / Firebase App Hosting | Same region as the data (D1); HTTPS |
| API (FastAPI) | Cloud Run in `me-central1` (`backend/Dockerfile`), min 2 instances, `RUN_BACKGROUND_JOBS=false` | Stateless; scales out |
| Worker | The same image on Cloud Run, command `uvicorn worker:app`, exactly 1 instance, CPU always allocated | Runs the background jobs (missed-dose monitor, panic delivery retries and emails, appointment reminders, video retention) once |
| Database / auth | Firebase (Firestore, Authentication) — Blaze plan for scheduled backups | Already in use |
| Private files | Firebase Storage (default bucket), deny-all `storage.rules`; API-only access with signed links | Already integrated (needs Blaze) |
| Online payment | Safepay hosted checkout + webhook | Integrated; merchant keys pending |
| Email | Any SMTP provider (e.g. Google Workspace, SendGrid) | Panic alert emails |

Data, files and services run in `me-central1` (Doha), decision D1; a database's region cannot be
changed later (section 7 covers the move from `nam5`).

## 2. One-time setup
1. **Firebase project** for production (separate from development). Enable Email/Password and
   Google sign-in. Add the production domain to *Authentication → Settings → Authorized domains*.
2. **Rules and indexes:** from the repo root
   `firebase deploy --only firestore:rules,firestore:indexes,storage --project <prod-project>`.
   Wait until all indexes show *Enabled* in the console.
3. **First admin:** run `backend/seed_firestore.py` against production once (service account set),
   then change that admin's password. Remove demo data the seed creates if not wanted.
4. **Firebase Storage:** upgrade to Blaze and enable Storage (same region as Firestore). The
   deny-all `storage.rules` is deployed in step 2; size and type limits are enforced by the API
   (videos 12 MiB MP4, documents 10 MiB PDF/PNG/JPEG/DOCX).
4a. **Safepay:** create the merchant account, copy the API key, secret key and webhook secret,
   and register the webhook `https://<backend-domain>/api/payments/safepay/webhook`. Test in
   `sandbox` first, then switch `SAFEPAY_ENVIRONMENT=production`.
5. **Backend environment** (`backend/.env.example` lists every variable): service account
   (`FIREBASE_CREDENTIALS=adc` on Cloud Run, or the key file mounted as a secret with
   `FIREBASE_SERVICE_ACCOUNT_PATH`), `RUN_BACKGROUND_JOBS=false` on the API (the worker runs them),
   `ALLOWED_ORIGINS=https://<frontend-domain>`, `DEFAULT_CENTER_ID`, `GEMINI_API_KEY`,
   `COHERE_API_KEY`, `FIREBASE_STORAGE_BUCKET` (optional), `SAFEPAY_*`,
   `FRONTEND_URL=https://<frontend-domain>`, SMTP settings, JaaS settings.
   `ENVIRONMENT=production`. **Never** set `ALLOW_LOCAL_MOCK` in production (the API refuses to start).
   Install with `pip install -r requirements.txt -c requirements.lock.txt`.
6. **Frontend environment:** `NEXT_PUBLIC_FIREBASE_*` for the production project,
   `NEXT_PUBLIC_API_URL=https://<backend-domain>`, `NEXT_PUBLIC_BANK_*`. Build once without
   `CSP_ENFORCE`, check the browser console for CSP report-only violations on login, Google
   sign-in, a video session and a document download, then build with `CSP_ENFORCE=true`.
7. **Close public sign-up** in Firebase: Authentication → Settings → User actions → untick
   *Enable create (sign-up)*. Admins create accounts through the API, which is unaffected.

## 3. Release procedure
1. CI green on the release commit (lint, type-check, build, backend tests, emulator rules tests).
2. Deploy rules and indexes first (they are backwards compatible with the previous frontend).
3. Deploy the API and the worker; check the API's `GET /health` and the worker's `GET /health`
   (every job `"stale": false`), and that the worker log shows "Background jobs started".
4. Deploy the frontend.
5. Smoke test with synthetic accounts: log in as each role; load Students; submit a journal; send a
   message; upload and download a document; check the Audit Log shows these actions.
6. Record the release (commit, date, who) in the project log.

**Rollback:** redeploy the previous frontend/backend build. Rules: `git checkout <previous> --
firestore.rules` and redeploy. Do not roll back rules past a change that newer records depend on
without checking the emulator tests.

## 4. Backups and recovery
- **Firestore:** scheduled daily export to a Cloud Storage bucket in the same region:
  `gcloud firestore export gs://<backup-bucket>/$(date +%F)` via Cloud Scheduler, keep 30 days.
  Point-in-time recovery (7 days) and delete protection are enabled on the database
  (`(default)` has delete protection; `care360-doha` is created with both).
- **Restore drill:** once per term, import the latest export into a scratch project and open it
  with a synthetic admin.
- **Stored files:** enable Object Versioning or a scheduled copy of the `student-documents/`
  prefix to a backup bucket. Progress videos are intentionally deleted after 30 days.
- **Auth users** are not in Firestore exports; export with `firebase auth:export` monthly and store
  encrypted.

## 5. Monitoring (post-launch)
| What | How | Alert when |
|---|---|---|
| API up | Uptime check on the API's `GET /health` every 1 min (Cloud Monitoring) | 2 consecutive failures |
| Worker and jobs | Uptime check on the worker's `GET /health`: 503 when any job has not succeeded for three of its intervals (panic delivery: 2 min) | 2 consecutive failures |
| Job errors | Log-based alert on `Background job`, `Failed to process missed dose`, `Panic delivery deferred` | Any occurrence in 15 min |
| API errors | Error rate of 5xx responses | > 2 % over 10 min |
| Firestore | Usage dashboard; `permission-denied` spikes in browser logs indicate a rules/query mismatch | Daily review |
| Costs | Firebase / Google Cloud budget alerts | 80 % of monthly budget |
| Security | Audit Log review by the centre admin | Weekly |

Incident procedure: acknowledge, note start time, check the uptime/log dashboards, roll back if a
release caused it, inform the centre admin, write a short post-incident note.

## 6. Performance and load testing plan
Target (SRS NFR-8): list pages load within 2 s on 4G for a centre of up to 200 students.
1. Seed a **staging** project with synthetic data at target scale (200 students, 90 days of journals
   and incidents) using the backend populate scripts.
2. Measure page load with Lighthouse (mobile profile) for Students, Daily Care, ABC Tracker and Admin
   dashboard; record LCP and total blocking time.
3. Load the API with k6 or Locust: 50 concurrent users for 10 minutes on document download links and
   AI-free endpoints; record p95 latency and error rate. Do not load-test Gemini endpoints (cost,
   quota).
4. Record results in this file and compare against the target; open defects for misses.

## 7. Region move to Doha (decision D1)

Firestore cannot change a database's location. The data moves to a second, named database
`care360-doha` in `me-central1` in the same project; Firebase Authentication is project-wide and
does not move. Requires the Blaze plan.

1. Create the database with protection on:
   `firebase firestore:databases:create care360-doha --location=me-central1 --delete-protection=ENABLED --point-in-time-recovery=ENABLED`
2. Make `firebase.json` deploy to both databases (`"firestore": [{"database": "(default)", ...},
   {"database": "care360-doha", "rules": "firestore.rules", "indexes": "firestore.indexes.json"}]`)
   and run `firebase deploy --only firestore`. Wait until every index shows *Enabled*.
3. Create the Storage bucket in `me-central1`, link it in *Storage*, deploy `storage.rules`, and set
   `FIREBASE_STORAGE_BUCKET` to its name.
4. In a quiet window, dry run then copy (backend venv):
   `python migrate_database.py` (counts) → `python migrate_database.py --apply` (copies and
   verifies). A rerun with `--apply` is safe and picks up late writes.
5. Set `FIRESTORE_DATABASE=care360-doha` (API) and `NEXT_PUBLIC_FIRESTORE_DATABASE=care360-doha`
   (frontend, build time), redeploy both, then `python migrate_database.py --verify`.
6. Smoke test every role (section 3, step 5). Keep `(default)` for a week with rules set to deny
   all writes, then disable its delete protection and delete it.

## 8. Containers and Cloud Run (`me-central1`)

One backend image serves both the API and the worker; the frontend has its own image. Neither
contains credentials. CI builds both images and smoke-tests them on every push.

**Build** (Cloud Build, from the repo root):
```
gcloud builds submit backend  --tag me-central1-docker.pkg.dev/<project>/care360/api
cp frontend/.env.local.example frontend/.env.production   # fill in NEXT_PUBLIC_* for production
gcloud builds submit frontend --tag me-central1-docker.pkg.dev/<project>/care360/web
```
(`frontend/.env.production` is gitignored; `CSP_ENFORCE=true` goes in it, or as a build arg, once
the CSP has been verified.)

**Service account:** create `care360-api@<project>.iam.gserviceaccount.com` with *Firebase Admin
SDK Administrator Service Agent*, *Cloud Datastore User*, *Storage Object Admin* on the files
bucket, and *Service Account Token Creator* on itself (signed download links without a key file).

**Deploy:**
```
gcloud run deploy care360-api --region me-central1 --image .../api \
  --service-account care360-api@<project>.iam.gserviceaccount.com --min-instances 2 \
  --set-env-vars ENVIRONMENT=production,FIREBASE_CREDENTIALS=adc,RUN_BACKGROUND_JOBS=false,FIRESTORE_DATABASE=care360-doha,... \
  --set-secrets COHERE_API_KEY=cohere-key:latest,SAFEPAY_SECRET_KEY=safepay-secret:latest,...

gcloud run deploy care360-worker --region me-central1 --image .../api \
  --command uvicorn --args worker:app,--host,0.0.0.0,--port,8080 \
  --service-account care360-api@<project>.iam.gserviceaccount.com \
  --min-instances 1 --max-instances 1 --no-cpu-throttling --no-allow-unauthenticated \
  --set-env-vars ENVIRONMENT=production,FIREBASE_CREDENTIALS=adc,FIRESTORE_DATABASE=care360-doha,...

gcloud run deploy care360-web --region me-central1 --image .../web --min-instances 1
```
Then set `ALLOWED_ORIGINS` and `FRONTEND_URL` on the API to the web URL, and
`NEXT_PUBLIC_API_URL` (rebuild) to the API URL.

**Why the worker is separate:** jobs are idempotent, but scanning in every API copy multiplies
reads and contends on the same records. With `RUN_BACKGROUND_JOBS=false` the API holds no state
between requests and can run as many copies as load needs. The worker must not scale past one.

**Scaling limits to know:**
- Rate limits are counted per process (`backend/rate_limit.py`); with N API copies a user can make
  up to N times the limit. Acceptable at this size; move the counters to Redis or Firestore if
  abuse appears.
- The missed-dose monitor rebuilds its medication schedule every `MEDICATION_SCHEDULE_TTL_SECONDS`
  (default 300) from one collection-group query; a medication added or changed is monitored
  within that time, inside the 60-minute grace period.
- Lists that grow with time are bounded: alert history pages of 50 (active alerts always in full),
  teletherapy and the therapy calendar from 90 days back (the calendar extends to the viewed
  month), home-plan logs the latest 120 per child. Students, staff and users are per-centre sets.
  Billing lists are complete by design (an unpaid invoice must never drop off the fee view).
