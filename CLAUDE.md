# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
./run.sh                      # start both servers (backend :8000, frontend :3000)

# Frontend (frontend/)
npm run dev                   # Next.js dev server
npm run build                 # production build — the real type gate
npx tsc --noEmit              # typecheck alone, much faster than a build
npm run lint                  # eslint (flat config, eslint.config.mjs)

# Backend (backend/)
python -m venv venv && .\venv\Scripts\activate   # Windows
pip install -r requirements.txt
python -m uvicorn main:app --reload --port 8000  # docs at /docs

# Firestore rules and indexes (repo root)
firebase deploy --only firestore:rules,firestore:indexes
```

There is no test suite and no test runner configured. `npx tsc --noEmit` then `npm run lint` is
the practical verification loop; `npm run build` is the final gate.

**`frontend/.env.local` is required even to build.** `lib/firebase.ts` calls `initializeApp` at
module scope, so prerendering crashes with `auth/invalid-api-key` when the `NEXT_PUBLIC_FIREBASE_*`
vars are absent. Copy `frontend/.env.local.example`; placeholder values are enough for a build.

Lint has no errors. The remaining warnings are almost all `react-hooks/set-state-in-effect`
(load-on-select effects), which are deliberate — see the rationale in `eslint.config.mjs`. Don't
add new ones: derive state instead (the ABC tracker keys its filters to the selected student).

### Data scripts (backend/, run with the venv active and `serviceAccountKey.json` present)

`seed_firestore.py` (demo users/students/center — idempotent), `populate_abc_data.py`,
`populate_daily_care.py`, `populate_sara_journal.py`, `migrate_database.py` (copies one Firestore
database to another, dry run by default; for the Doha move), `create_parent.py` (creates a Firebase Auth
user + profile, password from `SEED_PARENT_PASSWORD`), `cleanup_staff.py`, `fix_goals.py`.
`measure_panic_latency.py` (emulator by default; `--staging` only for students marked
`synthetic: true`) and `loadtest/locustfile.py` (staging only) produce the NFR figures; the browser
checks (axe, keyboard, 4G load) live in `qa/browser/`. All
bootstrap via `from firebase_admin_init import init_firebase, get_db` and write straight to
Firestore.

`backfill_scope_fields.py` is the one-off migration for the rules rewrite: it copies `centerId`
and `parentId` from each student onto records written before those fields existed, and resolves
the legacy `studentName` on invoices/payments back to a `studentId`. Dry-run by default; `--apply`
writes. Records whose student name is ambiguous or unknown are reported and left alone rather
than guessed at — guessing is the bug the migration exists to fix.

## Architecture

Two deployables plus Firestore, but **the frontend is the primary application**: it talks to
Firestore directly from the browser. The FastAPI backend is nearly vestigial.

### The data layer split (important)

- `frontend/lib/firestore-api.ts` — **the real data layer.** Direct Firestore SDK calls grouped
  into `studentsDb`, `dailyCareDb`, `abcDb`, `panicDb`, `notificationsDb`, `adminDb`. Every page
  and data-bearing component imports from here. Adding a feature means adding a method here.
- `frontend/lib/teletherapy-api.ts` — same shape, for the Teletherapy & Home Plan Bridge module
  (`teletherapyDb`, `homePlanDb`, `computeAdherence`).
- `frontend/lib/api.ts` — axios client for the FastAPI `/api/*` routes. Only one caller, and it is
  easy to miss: `panicDb.sendAlert` pulls it in through a dynamic `await import("./api")`, so a
  grep for static imports finds nothing. Everything else in it is unused.
- Live backend endpoints are the ones the browser cannot do alone: AI insights
  (`/ai-insights/*`, Gemini/Cohere), `POST /api/panic/alert` (staff fan-out plus email), regression
  observations (`/api/regression/*`), teletherapy tokens, progress videos and student documents
  (`/api/documents/*`), the last two backed by Firebase Storage (`backend/file_storage.py`; `storage.rules` denies
  all browser access) that only the API can touch. While the project stays on the free Spark plan
  (demo, no real data), `FILE_STORAGE_BACKEND=drive` swaps that storage for a private Google Drive
  folder (`backend/drive_storage.py`, set up once with `python drive_signin.py`); files are then
  served through five-minute signed `GET /api/files/{token}` links (`routers/file_links.py`), never
  Drive share links. Routers only call `file_storage`, so switching back is an env change. Online fee payment (`/api/payments/*`,
  Safepay hosted checkout, verified server-side, stored in server-only `onlinePayments`). Background jobs: missed-medication checks and appointment
  reminders (`appointment_reminders.py`, 24 h and 1 h before a session, de-duplicated through the
  server-only `appointmentReminders` collection). These jobs live in `backend/jobs.py`; the API runs them
  unless `RUN_BACKGROUND_JOBS=false`, and in production the separate `worker.py` runs them once
  (its `/health` reports stalled jobs). Server-side writes are audited via
  `backend/audit.py`. The rest of `backend/routers/{auth,students,daily_care,abc_tracker}.py` is
  dead code mirroring an older architecture — the Firestore schema still matches it.

Consequence: authorization is enforced by `firestore.rules`, not by backend middleware. Any new
collection or access pattern needs a matching rule there or reads/writes fail at runtime.

### Query/rule alignment — the thing most likely to bite you

Firestore refuses any list query it cannot *prove* satisfies the rules. Rules here authorise by a
denormalised `centerId` (staff) or `parentId` (guardian), so **every list query must carry the
matching `where` clause**, and **every write must denormalise both fields onto the record**.

That is what `AccessScope` and `scopeOf(profile)` exist for: list functions take a scope and add
the right filter via `scopeFilter()`. Filtering client-side after a broad fetch does not work —
it is denied outright, not merely inefficient. If a page suddenly renders empty with a
`permission-denied` in the console, this is almost always why.

Composite indexes live in `firestore.indexes.json`. Any new `where` + `orderBy` pair needs an
entry there or it throws `failed-precondition` at runtime.

### Auth and routing

`lib/auth-context.tsx` (`AuthProvider` in the root layout) owns Firebase Auth and loads the
`users/{uid}` profile into `profile`. The profile — not the Firebase user — drives everything:

- **There is no self-registration.** An admin creates every account through
  `adminDb.createUserAccount` → `POST /api/admin/users` (`backend/routers/accounts.py`, Admin SDK),
  approved on creation in the admin's own centre. The admin sets no password: the login gets a
  random one and the person is emailed a set-password link (`backend/account_invite.py` over SMTP
  when configured, else Firebase's own reset email sent from `adminDb.createUserAccount`). The rules refuse every client-side `users`
  create, and a user cannot write their own `role`, `status` or `centerId`. Legacy profiles may
  still be `pending` (blocking "Awaiting Approval" screen until `adminDb.approveUser`). The first
  admin is provisioned out-of-band by `backend/seed_firestore.py`, by design.
- `profile.role` is `admin | teacher | therapist | parent`. A `caregiver` role existed until
  Dec 2026 and was removed everywhere; a leftover caregiver profile or `students.caregiverIds`
  entry grants nothing (rules, API and `require_approved` all refuse it). Don't reintroduce it.
  `app/dashboard/layout.tsx` holds the
  `ROLE_PATHS` map that gates which `/dashboard/*` prefixes each role may visit and redirects
  otherwise. This is the single place role-based navigation is decided — update it when adding a
  dashboard route, and update `components/layout/Sidebar.tsx` to match.
- `/dashboard` and `/dashboard/[role]` are redirect-only shims: admins land on `/dashboard/admin`,
  everyone else on `/dashboard/students`.
- **Changing a student's parent** goes through `adminDb.linkParent` → `PUT
  /api/admin/students/{id}/parent` (`backend/routers/guardians.py`): it rewrites `parentId` on every
  record carrying it (`LINKED_COLLECTIONS`), because `linked()` in the rules requires each
  record's `parentId` to equal the student's. A new collection with `parentId` belongs in that list.
- **Database id:** both apps read `FIRESTORE_DATABASE` / `NEXT_PUBLIC_FIRESTORE_DATABASE` (empty
  = `(default)`); they must match.

`centerId` scopes almost every query; `"center-001"` is the default used throughout.

### Firestore collections

`users`, `students` (with `medicalProfile/main` and `carePlan/main` sub-documents — always the
literal doc id `main`), `dailyCareJournals`, `abcIncidents`, `panicAlerts`, `notifications`,
`staff`, `invoices`, `payments`, `centers`, `teletherapySessions`, `homePlanActivities`,
`homePlanLogs`, `homePlanMessages`, `milestoneObservations`, `regressionAlerts`,
`therapySessions`, `careMessages` (append-only care-team thread per child), `studentDocuments`
(metadata only; written by the API), `auditLogs` (append-only, admin-readable; written by
`lib/audit.ts` and `backend/audit.py`), `appointmentReminders` (server-only), `pushSubscriptions`
(server-only; optional device alerts, `backend/push.py`).

AI guardrails: every model call in `routers/ai_insights.py` goes through `backend/ai_guardrails.py`
(input: PII redaction, injection neutralising; output: safety, SMART and grounding checks; a failing
draft is discarded whole). `backend/evals/` measures them: `python -m evals.run_evals` (offline,
labelled cases, also run by `tests/test_ai_guardrails.py`) and `--live` (synthetic students against
Cohere). Add a labelled case there whenever a guardrail changes.

Record views: pages that open a child's records call `useStudentViewAudit` (`lib/use-view-audit.ts`);
add it to any new per-child page. AI endpoints audit their own reads (`ai.*`).

Audit trail: `firestore-api.ts`, `teletherapy-api.ts` and `therapy-timeline-api.ts` end with an
`instrument(...)` block that wraps write methods so each success records an audit entry. Add new
write methods to that block. Audit failures are swallowed, like notifications.

Conventions worth keeping:
- **Records carry denormalised `centerId` and `parentId`.** See the query/rule section above. Join
  keys are always ids, never names — billing used to match on `studentName` and leaked between
  families who shared one.
- **Prefer in-memory sorting for small result sets** (`TopBar.tsx` notifications, `homePlanDb`)
  rather than adding an index for a few dozen rows. Where `orderBy` is genuinely needed, the index
  is declared in `firestore.indexes.json`.
- **Notifications are written client-side** as a side effect of mutations, via the `notify()`
  helper in `firestore-api.ts`. Delivery failure is logged and swallowed — it must never take a
  care record down with it. The one exception is the panic alert staff fan-out, which lives in
  `backend/routers/panic.py`: it needs to read the centre's user directory, which the rules only
  grant to admins.
- Real-time UI uses `onSnapshot` with a cleanup unsubscribe. **Always pass the error callback.**
  On failure, render an explicit error state — never a plausible-looking fallback. Several
  dashboards used to substitute invented alert counts and notifications when Firestore failed,
  which made an outage indistinguishable from a quiet day.

### Backend placeholder mode

`backend/firebase_admin_init.py` contains a full hand-rolled mock Firestore
(`MockFirestoreClient` persisting to `mock_db.json`) that activates when `serviceAccountKey.json`
is absent, so the API boots without credentials. `verify_token` also fakes claims in that mode by
string-matching the role in the token. Real Firestore behaviour and the mock can diverge — trust
the real path.

## Conventions

- Commit messages must not name AI assistants or coding agents, and must not add AI/agent
  co-author trailers. Credit only human contributors who actually authored the change.
- Teletherapy sessions may only be scheduled for a student with a linked, approved parent;
  keep the frontend guard and the matching Firestore create rule in sync.
- **Styling is inline `style={{}}` plus the utility classes in `app/globals.css`** (`glass-card`,
  `btn-primary`, `btn-ai`, `btn-danger`, `btn-ghost`, `chip-*`, `data-table`, `tab-item`,
  `modal-box`, `sidebar-*`) driven by CSS custom properties (`--bg-gradient`, `--primary-dark`,
  `--accent-teal`, `--text-secondary`). Tailwind v4 is installed and imported but barely used —
  match the surrounding inline-style idiom rather than introducing Tailwind classes.
- Icons are **Lucide React vector icons only**. Emoji were deliberately stripped in commit
  `27bebe2`; don't reintroduce them, including in notification titles and toast text, where they
  crept back once already.
- **Never show fabricated data.** No mock rows, placeholder counts or invented fallbacks in a
  rendered view, and never seed sample records into Firestore from the UI. This is a care
  platform: an admin cannot tell an invented emergency from a real one. Render an empty state or
  an error state instead. Where a figure cannot be derived, say so — the attendance report shows
  what it inferred from daily care journals and states that it did.
- **Accessibility (WCAG 2.1 AA, audited with axe — `docs/TEST_RESULTS.md`):** every form control
  needs an accessible name (`htmlFor`/`id` or `aria-label`; a `<label>` merely placed beside a
  control does not count), and icon-only buttons need `aria-label`. White text goes on
  `--accent-teal-strong` or `--danger`, never on `--accent-teal` (2:1). Modals are
  `.modal-overlay > .modal-box` and close on a backdrop click; `ModalKeyboardSupport` (root layout)
  then gives them dialog semantics, focus trapping and Escape for free — keep that structure.
- Toasts via `react-hot-toast` (`Toaster` configured in the root layout).
- Nearly every component is `"use client"` — App Router is used for routing, not for RSC.
- Shared types live in `frontend/types/index.ts`; `firestore-api.ts` defines its own looser
  `StudentDoc` with an index signature for Firestore round-trips.

`frontend/CLAUDE.md` imports `frontend/AGENTS.md`, which warns that this Next.js version (16.4.6,
React 19) differs from older conventions — consult `node_modules/next/dist/docs/` before writing
framework-level code.

## Secrets

`backend/serviceAccountKey.json`, `backend/.env` and `frontend/.env.local` are gitignored and must
exist locally. Copy them from `backend/.env.example` and `frontend/.env.local.example`, which
document every variable the code reads.

`.gitignore` excludes `backend/*.json` wholesale, so new backend JSON fixtures need an explicit
negation to be committed. `frontend/.gitignore` excludes `.env*` with an exception for
`.env.local.example`.

Seed scripts take credentials from the environment (`SEED_PARENT_PASSWORD`) rather than carrying
them in the file.
