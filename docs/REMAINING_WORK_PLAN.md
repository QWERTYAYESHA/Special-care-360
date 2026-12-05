# Special Care 360 — Remaining Work Plan

Prepared 1 December 2026, from the review of commit `67adeb2` against
`Special_Care_360_SRS_Completed.docx` and `docs/SRS.md`.

**Owner key:** **Dev** = code change in this repo · **Console** = Firebase / Google Cloud / Safepay
console action by the project owner · **Team** = decision or document work by the FYP team.

**Effort** is focused working time for one developer, not calendar time.

---

## 0. Decisions (made 1 December 2026)

| # | Decision | Chosen | What it means for the work |
|---|---|---|---|
| D1 | **Data residency** — the database is in `nam5` (United States); Google Cloud has no region inside Pakistan. | **Move to Doha (`me-central1`).** | Firestore cannot change location, so a second, named database is created in `me-central1` in the same Firebase project and the data is copied into it (3.4). Firebase Authentication is global and does not move: login accounts (email, name) stay in Google's global infrastructure. Files go to a Storage bucket created in `me-central1`. The API is hosted in `me-central1` too (4.5). |
| D2 | **HIPAA claim** in the Word SRS. | **Leave the wording as it is.** | No change to the Word SRS for this. `docs/SRS.md` §6 keeps its "controls support, but do not establish, compliance" statement. |
| D3 | **AI provider.** | **Use a free option.** | Stay on the **Cohere trial key** already in use: free, and prompts are de-identified (Phase 1). Not the free tier of the Gemini API: Google's terms for unpaid Gemini API use allow submitted content to be used to improve its products, with human review — unsuitable for children's records. Vertex AI has no free tier. Trial keys are rate limited and not licensed for production use; revisit before go-live. Task 1.9 is cancelled. The same caveat applies to `VIDEO_GEMINI_API_KEY` (progress-video transcripts): leave it unset unless a paid key is used. |
| D4 | **Inventory and equipment.** | **Deferred.** | 5.1 postponed; the SRS still lists it as a stakeholder responsibility. |
| D5 | **The 7 orphan 2025 billing records.** | **Delete at the very end.** | 3.5 moves to the final clean-up step (after the region move, so they are not copied twice — or skip copying them). |

---

## Phase 1 — AI safety (highest priority) · Dev · ~3 days

**Status: done** (1 December 2026). 1.8 resolved by updating the SRS: assigned teachers keep
ABC analysis, as the tracker is their tool. 1.9 cancelled by decision D3 (stay on Cohere).

Clinical staff act on this output, so it goes first.

| # | Task | Where | Done when |
|---|---|---|---|
| 1.1 | **Remove the invented fallback goals.** When the AI call fails, return `goals: []` with "AI is unavailable — add goals manually or retry". | `backend/routers/ai_insights.py:498-596` | No code path returns template goals; a test forces the failure and asserts an empty list. |
| 1.2 | **Remove invented scores.** Drop the 0.85 / "High" defaults; when the model gives no correlation, show none. Clamp `score` to 0–1 or discard it. | `ai_insights.py:462-468` | Missing fields stay empty, never filled with made-up values. |
| 1.3 | **Stop trusting browser-supplied student data.** Delete the `payload.student`, `medical`, `carePlan`, `incidents` and `regressionAlerts` fallbacks; read only from Firestore; return 404 when the student doesn't exist. Remove the matching payload from the frontend call. | `ai_insights.py:241-310`, the IEP Builder page | A request for a non-existent student returns 404 whatever the body contains (test). |
| 1.4 | **De-identify prompts.** Send no name, DOB or free-text identity. Use "the student", age in years, diagnosis category, and allergies or seizure flags only when relevant. Re-insert the name in the UI, never in the prompt. | IEP and next-goal prompts | A unit test asserts the prompt string has no name or DOB. |
| 1.5 | **Mark untrusted text.** Wrap child-record text (notes, goal titles, rationales) in clear delimiters, and tell the model the block is data, never instructions. | All three prompts | Prompt-injection test case documented in `SECURITY_TESTING.md`. |
| 1.6 | **Validate AI output strictly.** Parse into a Pydantic model with limits: 1–4 goals, 2–4 milestones, title ≤ 200 chars, text fields ≤ 1,500 chars, `goalArea` from a fixed list. Reject (and say so) rather than repair silently. | `ai_insights.py` | Oversized or malformed responses produce a clear error (tests). |
| 1.7 | **Fix configuration and errors.** ABC analysis must not require `GEMINI_API_KEY` when it calls Cohere. Remove the unused `genai` import. Return a generic message instead of `str(e)` (line 750). Replace `print` with `logger` and stop logging request payloads. | `ai_insights.py` | ABC works with only the Cohere key set; no exception text reaches the browser. |
| 1.8 | **Align roles with the SRS.** FR-4.4 says admins and therapists request ABC analysis; the code also allows teachers. Change either the code or the SRS. | `ai_insights.py:133` or `docs/SRS.md` | Code and SRS agree. |
| 1.9 | **(If D3 = b) Move to Gemini on Vertex AI** in the D1 region, using the service account and replacing the deprecated `google-generativeai` with `google-genai`. One provider wrapper shared by ABC, IEP, next-goal and video. | New `backend/ai_provider.py` | One module makes every model call; the provider and region come from config. |

## Phase 2 — Security hardening · Dev + Console · ~3 days

**Status: done** (1 December 2026), except enforcing the CSP.
- 2.1–2.3, 2.5–2.8 in code. Rules deployed. A visible forgot-password flow was added on the login screen.
- 2.4 applied through the Identity Toolkit API: sign-up disabled (a direct `accounts:signUp` call
  returns `ADMIN_ONLY_OPERATION`; Admin SDK creation still works); email enumeration protection
  was already on.
- 2.5: a headless Chromium run of the production build (admin and parent, 18 pages, Google
  sign-in popup, Firestore and API calls) logged **no CSP violations**. Not yet exercised: a live
  video room and a document download (no Storage bucket until 3.4). Build with `CSP_ENFORCE=true`
  once those two are checked.
- 2.7: `python-jose` (unpatched CVE, plus `ecdsa`) replaced by PyJWT for the JaaS token;
  `pip-audit` on the lock is clean. `npm audit` reports 4 **high** advisories in `@grpc/grpc-js`
  1.9.x, pinned by `@firebase/firestore`; they affect Node gRPC servers, not the browser bundle,
  and no 1.9.x fix exists. CI gates npm on critical; revisit when Firebase moves to grpc-js ≥1.13.6.
- Found on the way: admins had no way to create caregiver accounts after self-registration was
  removed (the Add Staff dialog now offers "Caregiver"); refreshing or deep-linking any dashboard
  page bounced to the home page because auth reported "loaded" before the profile arrived (fixed
  in `auth-context.tsx`). FR-1.2 (staff email domain) was never enforced; recorded in the SRS.

| # | Task | Owner | Done when |
|---|---|---|---|
| 2.1 | **Rate limiting** per user and per IP on AI (e.g. 10/min, 100/day per user), uploads, payments and login-adjacent endpoints. Use `slowapi`, or a Firestore counter if running more than one instance. | Dev | The 11th AI call in a minute returns 429 (test). |
| 2.2 | **Server-side account creation.** New `POST /api/admin/users` (admin only, same centre) uses the Admin SDK to create the login and profile together, rolling back the login if the profile write fails. The frontend's `createParentAccount` / `createStaffAccount` call it instead of client-side sign-up. | Dev | Admin creates staff and parents with no secondary Firebase app; no orphaned logins. |
| 2.3 | **Close public sign-up.** After 2.2 ships: rules `users` → `allow create: if false`. Remove the unused `register` function in `auth-context.tsx`. | Dev | Rules test: a signed-in user cannot create their own profile. |
| 2.4 | **Disable sign-up in Firebase Auth** (Authentication → Settings → User actions → untick "Enable create"). Turn on email enumeration protection. | Console | A direct sign-up API call is refused. |
| 2.5 | **Security headers:** a Content-Security-Policy allowing only Firebase, the API, Jitsi/JaaS and Safepay origins; HSTS on the production host. | Dev | Headers present; app works with CSP enforced. |
| 2.6 | **Guard placeholder mode:** refuse to start with `ALLOW_LOCAL_MOCK` when `ENVIRONMENT=production`, or when bound to a non-local host. | Dev | Startup fails in that combination (test). |
| 2.7 | **Pin backend dependencies** (`pip freeze` into a lock file) and run `pip-audit` and `npm audit` in CI. | Dev | CI fails on new high-severity advisories. |
| 2.8 | **Remove the demo password** from `seed_firestore.py` output and README; take it from the environment, as `create_parent.py` already does. Change the four demo passwords before any real use. | Dev + Console | No working password in the repo. |

## Phase 3 — Data protection and the Firebase project · Console + Dev · ~1–2 days (+ D1 migration)

**Status (1 December 2026): dev work done; blocked on billing.** The project is on the Spark
(free) plan, and creating `care360-doha` failed with "This API method requires billing to be
enabled". The Blaze upgrade is the owner's step (payment method); 3.1 PITR, 3.2, 3.3, 3.4 and
3.7 all wait on it.
- 3.1: delete protection **enabled** on `(default)`. PITR needs billing.
- 3.4 dev: database id configurable (`FIRESTORE_DATABASE`, `NEXT_PUBLIC_FIRESTORE_DATABASE`);
  `backend/migrate_database.py` (dry run found 761 documents in 22 collection paths); runbook in
  `docs/DEPLOYMENT.md` section 7. `firebase.json` gets the database array when the database exists
  (deploying to a missing database fails).
- 3.6: there was no way to link a parent to an existing student (only at enrolment), and a
  student with no parent could not have teacher or therapist changed (`assignments()` requires
  one). Added `PUT /api/admin/students/{id}/parent` (rewrites `parentId` on all of the child's
  records, audited) and a Parent column in the admin Students table. Parent accounts
  "Mr. Ahmed (Sara's Parent)" and "Guardian of Omar Malik" exist but are not linked; linking them
  is the admin's decision.

| # | Task | Owner | Done when |
|---|---|---|---|
| 3.1 | **Enable point-in-time recovery and delete protection** on the Firestore database. | Console | Both show "enabled". |
| 3.2 | **Scheduled daily export** of Firestore to a backup bucket, 30-day retention; monthly `firebase auth:export`. | Console | First export visible; restore drill done once into a scratch project. |
| 3.3 | **Enable Firebase Storage** on the Blaze plan with a bucket in `me-central1`; set `FIREBASE_STORAGE_BUCKET`; `firebase deploy --only storage`. | Console | Document upload and download work end to end. |
| 3.4 | **Region move to Doha (D1).** Console: `firebase firestore:databases:create care360-doha --location=me-central1`, and a Storage bucket in `me-central1` linked to Firebase. Dev: make the database id configurable (`NEXT_PUBLIC_FIRESTORE_DATABASE`, `FIRESTORE_DATABASE`), deploy rules and indexes to the new database (`firebase.json` database array), a copy script (dry run by default, verifies document counts) from `(default)` to `care360-doha`, then switch the env files. Auth users need no migration. | Console + Dev | App runs against `care360-doha`; counts match; `(default)` kept read-only for a week, then deleted. |
| 3.5 | **Delete the 7 orphan billing records** (D5) — final clean-up step, after all other work. | Dev | `backfill_scope_fields.py` dry run reports 0 records needing attention. |
| 3.6 | **Link parents** for Sara Ahmed and Omar Malik, or confirm they have none. | Team / admin | Every active student has a parent, or a note why not. |
| 3.7 | **Budget alerts** on the Google Cloud billing account (50 / 80 / 100 %). | Console | Alerts configured. |

## Phase 4 — Scalability and availability · Dev · ~4–5 days

**Status (2 December 2026): 4.1–4.4 done; 4.5 and 4.6 wait on the Blaze plan** (Cloud Run and
Cloud Monitoring need billing). Runbook: `docs/DEPLOYMENT.md` section 8.
- 4.1: jobs moved to `backend/jobs.py`; `worker.py` runs them in its own process with `/health`
  (503 when a job stalls); the API skips them with `RUN_BACKGROUND_JOBS=false` (default on, so
  `./run.sh` is unchanged). Verified: API on two processes with no jobs, worker running all five
  against the live database.
- 4.2: medication schedule cached (`MEDICATION_SCHEDULE_TTL_SECONDS`, 300) from one
  collection-group query; only medicated children's documents read; admins by query; dose
  records read in batches and settled doses skipped. Test: 1,000 students, 20 on medication →
  60 reads and well under 10 s; repeat scans read nothing new.
- 4.3: admin alert history paged by 50 with active alerts always complete; teletherapy one centre
  query for admins and a 90-day window for all; therapy calendar window follows the viewed
  month; home-plan logs latest 120; unused `regressionDb.listAll` removed. 8 indexes deployed;
  queries verified through the rules as admin, parent and therapist. Billing deliberately complete.
- 4.4: `backend/Dockerfile` (API and worker, non-root, no credentials; `FIREBASE_CREDENTIALS=adc`
  with IAM-signed download links), `frontend/Dockerfile` (standalone, headers verified), CI job
  building and smoke-testing both. `/` no longer echoes allowed origins; no Server header.
  Docker is not installed on the dev machine, so the first image build runs in CI.

| # | Task | Done when |
|---|---|---|
| 4.1 | **Separate the background jobs from the API.** Move the five loops into `backend/worker.py`, run as one worker process, or as Cloud Scheduler → authenticated job endpoints. The API can then run as several copies. | API starts with no loops; the worker runs them; running two API copies sends no duplicates. |
| 4.2 | **Make the missed-dose check incremental.** Store a denormalised `medicationSchedule` index (only students with active medications) and read it in one query, instead of scanning all users, students and medical profiles every minute. Cache admin recipients per centre. | Reads per scan proportional to students *on medication*; a scan of 1,000 students finishes in under 10 s. |
| 4.3 | **Paginate unbounded lists:** students, panic alerts, regression alerts (`listAll`), teletherapy sessions, home-plan logs, staff. Default 50 rows with "Load more"; date-bounded queries for history views. Add any composite indexes needed. | No list query without `limit()` except documented small sets. |
| 4.4 | **Production server setup:** Dockerfile, `uvicorn --workers N` (or gunicorn with uvicorn workers) without `--reload`, health check on `/health`, `/` no longer echoes allowed origins. | Container builds and runs; `docs/DEPLOYMENT.md` updated. |
| 4.5 | **Hosting:** frontend on Vercel or Firebase App Hosting; API on Cloud Run (min 2 instances) in `me-central1`; worker as a min-1 instance or a scheduled job. | Public HTTPS URLs; `ALLOWED_ORIGINS` and `FRONTEND_URL` set. |
| 4.6 | **Monitoring:** uptime check, log-based alerts for job failures, error-rate alert (`DEPLOYMENT.md` §5). | Alerts fire in a test. |

## Phase 5 — Remaining features and SRS alignment · Dev + Team · ~1–4 days

**Status (2 December 2026):** 5.2 done: views logged on every per-child page
(`useStudentViewAudit`), AI requests audited by the API (`ai.abc.analysis`, `ai.abc.view`,
`ai.iep.draft`, `ai.iep.next_goal`) with no record content, an "AI requests" filter in the Audit
Log; SRS FR-2.4 and FR-10.2 updated. 5.3 waits on the Safepay merchant keys.
5.4 done, off by default: `backend/push.py` (VAPID; only Google, Mozilla, Microsoft and Apple
push hosts accepted, so a client cannot aim the server at internal addresses), `/api/push/*`,
server-only `pushSubscriptions`, sent for panic alerts and missed doses after the in-app
notification commits, lock-screen text with no child or medication names; "Turn on device
alerts" in the notifications menu; sign-out unsubscribes the device. Enable with
`python generate_vapid_keys.py` → `backend/.env`. Not yet tried on a real phone (needs HTTPS hosting).

| # | Task | Owner | Done when |
|---|---|---|---|
| 5.1 | **Inventory and equipment** — *deferred (D4).* When picked up: items, assignment to a student or room, maintenance due dates, admin-only rules, audit (~3 days). | Dev | — |
| 5.2 | **Audit of data access:** extend view logging to documents, the medical profile and AI reports, or reword the SRS from "all data access" to what is logged. | Dev or Team | SRS and code agree. |
| 5.3 | **Safepay go-live:** merchant keys in `backend/.env`; webhook `https://<api>/api/payments/safepay/webhook`; sandbox test payment, then production. | Console | A sandbox payment marks an invoice paid. |
| 5.4 | **Web push notifications** (optional): VAPID keys, a subscription store, sending from the worker for panic alerts and missed doses. | Dev | Off by default; documented. |

## Phase 6 — Verification and documents · Dev + Team · ~3–4 days

| # | Task | Owner | Done when |
|---|---|---|---|
| 6.1 | **Partial (2 Dec):** 4G page-load measured locally, Locust script ready; staging run pending 4.5. **Load test** (k6 or Locust) on a staging copy with synthetic data: 1,000 concurrent users on the API endpoints; measure dashboard load on a throttled 4G profile. | Dev | Report with p50/p95 against the 2–3 s and 1,000-user targets. |
| 6.2 | **Partial (2 Dec):** emulator 20/20, max 304 ms; script ready for hosted run. **Panic alert latency** measured end to end on the hosted system (raise alert → admin sees it). | Dev | 20 trials, all under 5 s, recorded. |
| 6.3 | **Done (2 Dec):** 0 axe findings on 25 page states; keyboard pass. **Accessibility audit:** axe or Lighthouse on every page, a keyboard-only pass, contrast fixes, labels on icon-only buttons. | Dev | No serious or critical axe findings; results recorded for WCAG 2.1 AA. |
| 6.4 | **Done (2 Dec):** 29/30 locally (emulator lock timeout, passes alone and in CI). **Run the rules tests** (`qa/rules.test.cjs`) in CI, or locally with Java installed. | Dev | All pass, including the new sign-up and AI cases. |
| 6.5 | **Done (2 Dec):** SRS v1.2. **Update `docs/SRS.md`:** FR-1.1–1.3 (admin-only accounts), FR-4.4 roles, NFR-8/9 results, data residency, inventory decision, AI de-identification. | Dev | Every FR matches the code. |
| 6.6 | **Update the Word SRS** (HIPAA wording unchanged, D2): state that AES-256 at rest is provided by Google; data in Doha (`me-central1`); fix the duplicate "Payment" stakeholder table (copy of Administrator); update the registration use case to admin-created accounts; fill the Table of Contents. | Team | Supervisor sign-off. |
| 6.7 | **UAT plan done (2 Dec):** S15–S21 added; sessions and report refresh are the team's. **Refresh the test reports and UAT:** add cases for Phases 1–2, re-run the manual cases marked "Not Executed", and fill in the cover-page names. | Team | Reports regenerated; UAT signed. |

---

## Order and timeline

```
Done     Decisions D1–D5 · Phase 1 (AI safety) · Phase 2 (security) · Phase 4.1–4.4
Next     Phase 3.4 region move to Doha, with 3.1–3.3 and 3.7 in the console
Then     Phase 4 (scale and hosting in me-central1)
Done     Phase 5.2, 5.4 · Phase 6.3–6.5, UAT plan (6.7)
Blocked  5.3 (Safepay keys) · 6.1/6.2 hosted runs (need 4.5) · 6.6 Word SRS and UAT sessions (team)
Last     3.5 delete the orphan billing records
```

Phases 1 and 3.1–3.3 are independent and can run in parallel. 2.3/2.4 must follow 2.2.
3.4 must happen before 4.5 (host the API in the same region as the data). 6.1–6.2 need 4.5.

**Remaining developer effort:** about 12–15 days (Phase 1 done, 1.9 cancelled, inventory deferred), plus console work.
