# Special Care 360 — QA Test Progress & Defect Log

Last updated: 2026-12-05 21:39 PKT (`+05:00`)

> **Note (7 Dec 2026):** the caregiver role was removed from the application after these tests ran.
> Caregiver results below are kept as a historical record of what was tested at the time.

---

## Reconciliation (2026-12-05 21:39 PKT)

Read-only re-check of the committed QA evidence after handoff. No source files (`frontend/`, `backend/` except `backend/tests`, `firestore.rules`, `storage.rules`) were modified.

### Real commands and outputs
- `cd backend; python -m pytest --collect-only -q` -> **191 tests collected**.
- Per-file collection: `test_api_security.py` 14, `test_appointment_reminders.py` 6, `test_caregiver_access.py` 4, `test_documents.py` 4, `test_file_storage.py` 5, `test_identity_initialization.py` 2, `test_iep_access.py` 9, `test_medication_monitor.py` 5, `test_payments.py` 8, `test_pytest_auth_and_access.py` 24, `test_pytest_clinical_and_ai.py` 26, `test_pytest_payments_teletherapy_files.py` 22, `test_pytest_safety_and_reminders.py` 16, `test_pytest_stage3_security_and_retry.py` 11, `test_regression.py` 19, `test_regression_emulator.py` 1, `test_safety_delivery.py` 10, `test_safety_emulator.py` 2, `test_teletherapy_provider.py` 3.
- `cd backend; ALLOW_LOCAL_MOCK=true python -m pytest -q` -> **178 passed, 10 failed, 3 skipped** (12.85s; 30 subtests passed). Skips: `test_safety_emulator.py` (2) + `test_regression_emulator.py` (1) because `FIRESTORE_EMULATOR_HOST` was unset.
- Stage 2 pytest subset (4 files) -> **88 collected: 84 passed, 4 failed** (7.41s). This matches the Stage 2 table above and the earlier agent's report.
- Stage 3 pytest (`test_pytest_stage3_security_and_retry.py`) -> **11 collected: 5 passed, 6 failed** (5.42s). This matches the Stage 3 section.
- `Import-Csv docs/test_cases_backend.csv` before this update -> **126 rows: 122 Pass, 4 Fail, 0 Not Executed**; modes **88 Mock, 38 Emulator**. After adding the 11 Stage 3 rows: **137 rows: 127 Pass, 10 Fail, 0 Not Executed**; modes **99 Mock, 38 Emulator**.

### Explanation of the 61 vs 88 discrepancy
- The handoff's "61 tests (58 pass/3 fail) in `test_pytest_stage2_functional.py`" was incorrect: **no `test_pytest_stage2_functional.py` exists**. The Stage 2 pytest suite is split across 4 files (`auth_and_access` 24, `clinical_and_ai` 26, `payments_teletherapy_files` 22, `safety_and_reminders` 16 = **88**).
- The earlier agent's "88 tests (84 pass/4 fail)" is correct and was re-confirmed by this run.
- Full-suite total = **191** = 92 classic `unittest` tests (`test_*.py`) + 88 Stage 2 pytest + 11 Stage 3 pytest. The 10 failures = 4 Stage 2 (BUG-08, BUG-09, BUG-10, BUG-11) + 6 Stage 3 (BUG-12 x5 cases, BUG-13 x1).
- Corrected the per-file narrative counts: `test_pytest_clinical_and_ai.py` **25 -> 26** and `test_pytest_safety_and_reminders.py` **17 -> 16** (total remains 88).
- `docs/TEST_PROGRESS.md` and `docs/test_cases_backend.csv` agreed with the real Stage 2 pytest and Stage 3 pytest counts; the wrong numbers were in the handoff prose, not in the committed doc. The handoff's "123 CSV rows / 31 Not Executed" was wrong: the CSV has **0 Not Executed** rows (the 22 Not Executed cases are in the Excel manual workbook, not this CSV).

### `firestore.rules` history
- `git show --stat 70eaeef` (the QA test commit) contains **no `firestore.rules` change**.
- `git log -- firestore.rules` last substantive change: **d9561ac** (2026-11-26 23:55:54 +0500, Amna Sajjad, "Add documents, payments, messaging, PWA support and security updates").
- The current blob `eda21d6` entered this branch via merge **dd5c936** (2026-12-04 12:29:57 +0500, Ayesha Liaqat, "Merge origin/main keeping student access updates without centerId").
- `git diff HEAD~3 -- firestore.rules` shows `9d96be6..eda21d6`, but that is the net effect of the merge (`HEAD~3` resolves to `00b4c6e`, whose tree has the old blob), **not a QA edit**. **Correction:** the handoff statement "Firestore rules hardened for regressionAlerts [during QA]" was wrong; the `regressionAlerts` rule already existed in project code.

### BUG-09 precision
- **True:** `GET /api/students` denies approved caregivers with `403 {"detail":"Role is not authorized for this action"}` because `backend/routers/students.py:40` calls `require_role(current_user, ["admin","teacher","therapist","parent"])`, omitting `"caregiver"`. This contradicts `backend/middleware/student_access.py:26` (which allows `caregiver` when `uid in caregiverIds`) and `firestore.rules`.
- **False:** "POST /api/students stores no centerId". `StudentCreate.centerId` exists with default `DEFAULT_CENTER_ID` (`backend/models/schemas.py:29`); `data = body.model_dump()` (`students.py:70`) includes it and `batch.create(reference, data)` (`students.py:75`) stores it. The handoff's added detail was wrong; the committed BUG-09 entry (caregiver 403 only) is correct.

### Screenshot and Stage 4 artifact check
- `docs/screenshots/smoke_admin.png` **exists** (383,155 bytes) and was committed in `70eaeef` (`Bin 0 -> 383155 bytes`). The handoff statement that it was "deleted / no screenshots" was wrong.
- No `playwright.config.*`, no `*.spec.*`/`*.e2e.*`, no `e2e/` or `playwright/` folder, and no Playwright dependency in `frontend/package.json`. Stage 4 is still not started. The doc itself contains no Stage 4 / Playwright / screenshot section; the prior handoff's attribution of those statements to this file was incorrect.

---

## Stage 1 — Baseline Repository Verification, Stack Audit & Existing Test Execution

### 1. Stack & Architecture Verification (vs Prompt / README Claims)
| Area | Claimed in Prompt / README | Verified Reality in Codebase |
| --- | --- | --- |
| **Frontend** | Next.js 16 + React 19 + TypeScript in `frontend/` | Verified in `frontend/package.json` (`next: 16.4.6`, `react: 19.2.4`, `typescript: ^5`). **Caveat:** locally installed `frontend/node_modules/next/package.json` is still `16.2.4` (stale `node_modules`). |
| **Backend** | FastAPI + Firebase Admin in `backend/` | Verified (`backend/requirements.txt`, `backend/main.py`). Per `CLAUDE.md`, `frontend/lib/firestore-api.ts` is the primary data layer and `backend/routers/{auth,students,daily_care,abc_tracker}.py` are legacy/vestigial; live backend routes are AI insights, panic fan-out/email, regression, teletherapy tokens, progress videos, documents, payments, plus background loops. |
| **Authorization** | Lives in `firestore.rules` | Verified (`firestore.rules`, 284 lines). Backend endpoints also verify Firebase ID tokens and re-check child/role/center access (`backend/middleware/auth_middleware.py`, `backend/middleware/student_access.py`). |
| **Firebase Storage** | Backend-only, deny-all `storage.rules` | Verified (`storage.rules` lines 8–10: `allow read, write: if false;`; accessed via Admin SDK in `backend/file_storage.py`). |
| **Teletherapy** | Jitsi / JaaS | Verified (`backend/routers/teletherapy.py`, `TELETHERAPY_PROVIDER=jitsi|jaas`, RS256 JWT via `python-jose`). |
| **Payments** | Safepay + manual bank transfer | Verified (`backend/routers/payments.py` + `frontend/lib/payments-api.ts` + `firestore.rules`). |
| **AI Provider** | Gemini AI | **Partial mismatch:** `backend/routers/progress_videos.py` uses `VIDEO_GEMINI_API_KEY` (`gemini-3.8-flash` default), whereas `backend/routers/ai_insights.py` imports deprecated `google-generativeai` (`GEMINI_API_KEY` in one path) **and** relies primarily on **Cohere** (`COHERE_API_KEY`, `https://api.cohere.com/v1/chat`) for IEP/ABC/next-goal generation. |
| **Roles & Registration** | Roles: Admin, Teacher, Therapist, Parent, Caregiver. Staff register with `@specialcare360.com`; self-registration needs admin approval. | **Significant mismatch (see BUG-01 & BUG-03):** Roles are all 5 in `firestore.rules` and login UI (`frontend/app/page.tsx`), **but** commit `67adeb2` removed self-registration from `frontend/app/page.tsx` and blocked unprofiled Google sign-in (`frontend/lib/auth-context.tsx`). No `@specialcare360.com` domain check exists anywhere in active UI or backend registration endpoints (`backend/routers/auth.py` and `auth-context.tsx:register` have none). |

---

### 2. What Ran in Stage 1 & Real Execution Results

| Suite / Gate | Command Run | Real Result | Notes / Environment |
| --- | --- | --- | --- |
| **Backend CI Suite** (`backend/tests`) | `ALLOW_LOCAL_MOCK=true python -m unittest discover -s tests -v` (in `backend/`) | **92 discovered: 89 Passed, 0 Failed, 3 Skipped** (6.129s) | Skipped: `test_regression_emulator.py` (1) and `test_safety_emulator.py` (2) because `FIRESTORE_EMULATOR_HOST` is not running. Emits `FutureWarning` for deprecated `google.generativeai`. |
| **Automated Unit Suite** (`automated_unit_testing/backend_unit_tests`) | `PYTHONPATH=backend ALLOW_LOCAL_MOCK=true python -m unittest discover -s automated_unit_testing/backend_unit_tests -v` | **69 Passed, 0 Failed** (0.078s) | Integrity caveat logged as **BUG-05**: `test_unit_auth.py` (9) only tests an in-memory `Store` simulation rather than real auth code; `test_unit_student_access.py` (13) patches `require_approved` to bypass `centerId`. |
| **Frontend TypeScript** | `npm run typecheck` (`tsc --noEmit` in `frontend/`) | **Passed (exit 0)** | — |
| **Frontend ESLint** | `npm run lint` (`eslint` in `frontend/`) | **Passed with 22 warnings, 0 errors** | Mostly `react-hooks/set-state-in-effect`; includes 1 unused import (`UserCheck` in `admin/page.tsx:38`) and 1 `exhaustive-deps` warning (`TherapySessionModal.tsx:117`). |
| **Frontend Build (Default / Turbopack)** | `npm run build` (with CI placeholder `NEXT_PUBLIC_FIREBASE_*` env vars) | **FAILED (exit 1)** | `TurbopackInternalError: reading dir "C:\Users\HP\Downloads\src" - Access is denied (os error 5)` because `C:\Users\HP\package-lock.json` caused Turbopack to infer `C:\Users\HP` as workspace root (see **BUG-02**). |
| **Frontend Build (Webpack fallback)** | `npx next build --webpack` (with CI placeholder env vars) | **Compiled & Typechecked, FAILED at prerender (exit 1)** | Compiled in 37.5s and finished TypeScript, then failed generating static page 5/20 (`/dashboard/iep-builder`) with Windows sandbox `EPERM: operation not permitted, mkdir`. |
| **Commit Attribution Check** | `node scripts/check-commit-messages.mjs HEAD HEAD~5` | **Passed (exit 0)** | Checked 6 commits; no AI/agent attribution found. |
| **QA Emulator Suite** (`qa/`) | Inspection only (`Test-Path qa\node_modules`, `java -version`, `firebase --version`) | **NOT RUN (Blocked)** | `qa/` has 30 tests (`rules.test.cjs`: 14, `workflows.test.cjs`: 14, `safety-emulator.test.cjs`: 2). Blocked locally because `qa/node_modules`, Java, and Firebase CLI are not installed. |
| **Manual QA Workbooks** (`special_care_360_testing/`) | Inspection via `openpyxl` | **35 cases total: 13 Pass, 22 Not Executed** | Only `TC-A01`–`TC-A13` (Admin) executed; `TC-A14`–`TC-A16`, all Teacher (`TC-T01`–`TC-T07`), Therapist (`TC-TH01`–`TC-TH05`), Parent (`TC-P01`–`TC-P05`), and Caregiver (`TC-C01`–`TC-C02`) cases are `Not Executed`. `docs/UAT_PLAN.md` is also unexecuted. |

#### Per-File Breakdown of Automated Suites
- **`backend/tests/` (92 tests total):** `test_api_security.py` (14), `test_appointment_reminders.py` (6), `test_caregiver_access.py` (4), `test_documents.py` (4), `test_file_storage.py` (5), `test_identity_initialization.py` (2), `test_iep_access.py` (9), `test_medication_monitor.py` (5), `test_payments.py` (8), `test_regression.py` (19), `test_regression_emulator.py` (1, skipped), `test_safety_delivery.py` (10), `test_safety_emulator.py` (2, skipped), `test_teletherapy_provider.py` (3).
- **`automated_unit_testing/backend_unit_tests/` (69 tests total):** `test_unit_abc_tracker.py` (10), `test_unit_auth.py` (9), `test_unit_daily_care.py` (9), `test_unit_medication_schedule.py` (11), `test_unit_panic.py` (9), `test_unit_student_access.py` (13), `test_unit_therapy_sessions.py` (8).
- **`qa/` (30 tests total, blocked locally):** `rules.test.cjs` (14), `workflows.test.cjs` (14), `safety-emulator.test.cjs` (2).
- **`.github/workflows/ci.yml`:** Runs 4 jobs (`commit-metadata`, `verify` [lint/typecheck/build], `backend-tests`, `firestore-tests`).

---

### 3. Blockers
1. **No Local Firebase Emulator Runtime:** Java JDK, `firebase` CLI, and `qa/node_modules` are missing on this machine, blocking local execution of all 30 `qa/*.test.cjs` tests and 3 `backend/tests/*_emulator.py` tests.
2. **Missing Local Env Files:** `frontend/.env.local`, `backend/.env`, and `backend/serviceAccountKey.json` are absent (gitignored). Frontend builds require `NEXT_PUBLIC_FIREBASE_*` placeholders.
3. **Windows Sandbox Filesystem Restrictions:** `EPERM mkdir` during `next build --webpack` static page generation and parent-directory `Access is denied` under Turbopack.

---

### 4. Defect & Bug Log (Stage 1)

#### BUG-01 — Caregiver Accounts Cannot Be Created Anywhere in the UI *(Child of Parent Issue: Caregiver Role End-to-End; see Stage 2 §3)*
- **Severity:** High
- **Module:** Authentication & User Provisioning (`frontend/app/page.tsx`, `frontend/lib/auth-context.tsx`, `frontend/app/dashboard/admin/page.tsx`, `frontend/lib/firestore-api.ts`)
- **Steps to Reproduce:**
  1. Open login page (`frontend/app/page.tsx`). Self-registration was removed in commit `67adeb2`; the footer instructs users to ask the centre admin.
  2. Sign in with Google as a new caregiver (`frontend/lib/auth-context.tsx:93-113`); access is refused because no profile exists.
  3. Log in as Admin (`frontend/app/dashboard/admin/page.tsx`) -> Staff tab -> click **Add Staff Member** (`role` dropdown only offers `Teacher`, `Therapist`, `Admin`; `adminDb.createStaffAccount` in `firestore-api.ts` only types `"teacher" | "therapist" | "admin"`).
  4. Open **Add New Student** modal -> `+ New Parent` only creates `role: "parent"`.
- **File / Line:** `frontend/app/page.tsx:406-409`, `frontend/lib/auth-context.tsx:93-114`, `frontend/app/dashboard/admin/page.tsx:1380-1392, 2600+`, `frontend/lib/firestore-api.ts` (`createStaffAccount` / `createParentAccount`).
- **Expected vs Actual:**
  - *Expected:* Either caregivers can self-register (pending admin approval per `README.md` / `TC-C01`) OR admins have an interface to provision caregiver accounts before linking them to students.
  - *Actual:* There is zero UI flow to create a caregiver account, leaving `caregiverAccounts` empty (`"No approved caregiver accounts found"`) unless created directly in Firestore/scripts.
- **Status:** Open (awaiting user approval before code diff).

#### BUG-02 — `npm run build` Fails Under Turbopack When Parent Folder Has a Lockfile & Local `node_modules` Is Stale
- **Severity:** High
- **Module:** Frontend Build & Dependency Configuration (`frontend/next.config.ts`, `frontend/package.json`)
- **Steps to Reproduce:**
  1. Ensure `C:\Users\HP\package-lock.json` exists above workspace (or another lockfile outside `frontend/`).
  2. Run `npm run build` inside `frontend/` with placeholder Firebase env vars.
- **File / Line:** `frontend/next.config.ts:1-27`, `frontend/package.json:19` (`next: 16.4.6` vs installed `frontend/node_modules/next/package.json:3` reporting `16.2.4`).
- **Expected vs Actual:**
  - *Expected:* `next build` resolves workspace root to `frontend/` and completes production build cleanly on `next@16.4.6`.
  - *Actual:* Next.js logs multiple lockfiles, infers `C:\Users\HP` as root, and crashes with `TurbopackInternalError: reading dir "C:\\Users\\HP\\Downloads\\src" - Access is denied (os error 5)`. Local `node_modules` is also on `16.2.4` instead of `16.4.6`.
- **Status:** Open.

#### BUG-03 — Contradictory Auth Rules, `@specialcare360.com` Requirement, and Outdated Manual Test Expectations
- **Severity:** Medium
- **Module:** Documentation, Auth Rules & Manual QA Reports (`README.md`, `CLAUDE.md`, `docs/SRS.md`, `firestore.rules`, `frontend/app/page.tsx`, `special_care_360_testing/*.xlsx`)
- **Steps to Reproduce:**
  1. Compare `README.md:107-116` and `docs/SRS.md:91-92` ("self-registration pending", "Staff must register with an `@specialcare360.com` address") against `frontend/app/page.tsx` and `frontend/lib/auth-context.tsx`.
  2. Compare `Special_Care_360_Testing_Report_FYP.xlsx` (`TC-A02`, `TC-A03`, `TC-C01`) against `frontend/app/page.tsx:112-115`.
- **File / Line:** `README.md:107-116`, `docs/SRS.md:91-92`, `firestore.rules:62-65`, `frontend/app/page.tsx:112-115, 406-409`, `frontend/lib/auth-context.tsx:117-133`, `backend/routers/auth.py:13-96`.
- **Expected vs Actual:**
  - *Expected:* Code, Firestore rules, docs, and manual test cases agree on account creation policy, staff email domain enforcement (`@specialcare360.com`), and neutral login error messages.
  - *Actual:* UI uses admin-only account creation with no `@specialcare360.com` domain check anywhere; `firestore.rules:62-65` and unused `AuthContext.register` / `backend/routers/auth.py` still allow pending self-registration; `TC-A02`/`TC-A03` expect `"Wrong password"`/`"Wrong email"` while `page.tsx:115` returns `"Incorrect email or password."`.
- **Status:** Open.

#### BUG-04 — Deprecated `google-generativeai` Package & Split AI Provider Configuration
- **Severity:** Medium
- **Module:** Backend AI Insights & Progress Videos (`backend/requirements.txt`, `backend/routers/ai_insights.py`, `backend/routers/progress_videos.py`)
- **Steps to Reproduce:**
  1. Run `python -m unittest discover -s tests -v` in `backend/`.
  2. Inspect `backend/routers/ai_insights.py` and `backend/routers/progress_videos.py`.
- **File / Line:** `backend/requirements.txt:10`, `backend/routers/ai_insights.py:11, 147-186, 427-443, 634-713`, `backend/routers/progress_videos.py:256-259`.
- **Expected vs Actual:**
  - *Expected:* Maintained SDK (`google-genai`) and consistent, documented AI provider configuration.
  - *Actual:* `import google.generativeai` triggers a `FutureWarning` stating support has ended; `ai_insights.py` mixes Gemini (`GEMINI_API_KEY`) and Cohere (`COHERE_API_KEY`), while `progress_videos.py` uses `VIDEO_GEMINI_API_KEY` with default model `gemini-3.8-flash` via REST `v1beta/interactions`.
- **Status:** Open.

#### BUG-05 — `automated_unit_testing` Auth & Student-Access Tests Do Not Exercise Production Logic Faithfully
- **Severity:** Medium
- **Module:** Automated Unit Tests (`automated_unit_testing/backend_unit_tests/`)
- **Steps to Reproduce:**
  1. Inspect `automated_unit_testing/backend_unit_tests/test_unit_auth.py` and `test_unit_student_access.py`.
- **File / Line:** `automated_unit_testing/backend_unit_tests/test_unit_auth.py:1-233`, `automated_unit_testing/backend_unit_tests/test_unit_student_access.py:13-38`.
- **Expected vs Actual:**
  - *Expected:* Unit tests import and assert against the real production auth/access code paths (or accurately represent production constraints).
  - *Actual:* `test_unit_auth.py` never imports `routers/auth.py` or frontend auth logic (only tests local dictionary helpers in the test class); `test_unit_student_access.py` monkeypatches `require_approved` to drop the `centerId` requirement that production `backend/middleware/auth_middleware.py:54-58` and `firestore.rules:10` actually enforce.
- **Status:** Open.

#### BUG-06 — 63% of Manual Test Cases & Entire UAT Plan Are Unexecuted; 22 ESLint Warnings Present
- **Severity:** Low
- **Module:** QA Documentation & Frontend Code Quality (`special_care_360_testing/`, `docs/UAT_PLAN.md`, `frontend/`)
- **Steps to Reproduce:**
  1. Inspect `special_care_360_testing/Special_Care_360_Testing_Report_FYP.xlsx` and `docs/UAT_PLAN.md`.
  2. Run `npm run lint` in `frontend/`.
- **File / Line:** `special_care_360_testing/Special_Care_360_Testing_Report_FYP.xlsx` (`TC-A14`–`TC-C02`), `docs/UAT_PLAN.md:72-106`, `frontend/app/dashboard/admin/page.tsx:38`, `frontend/components/therapy-timeline/TherapySessionModal.tsx:117` (plus 20 hook-effect warnings).
- **Expected vs Actual:**
  - *Expected:* All role workflows tested and signed off before final FYP panel; zero unused-import / exhaustive-deps lint warnings.
  - *Actual:* 22/35 manual cases are `Not Executed`; UAT §8 & §10 are blank; ESLint outputs 22 warnings.
- **Status:** Open.

---

## Stage 1b — Gap Closure: Backend Boot, Secrets Scan, AI Models, Module/Claims Audit & Proposed Diffs

Date: 2026-12-04 23:36 PKT (`+05:00`)

### 1. Backend Boot & `/health` Check (`ALLOW_LOCAL_MOCK=true`)
- **Command:** `python -m uvicorn main:app --host 127.0.0.1 --port 8014` in `backend/` with `ALLOW_LOCAL_MOCK=true`.
- **Startup Result:** **Started cleanly** in `PLACEHOLDER / MOCK DATABASE MODE` (`serviceAccountKey.json` absent; `Missed-dose monitoring and appointment reminders are disabled in placeholder Firestore mode`; emits `FutureWarning` on `import google.generativeai`).
- **Probe Result (bypassing sandbox env proxy via `httpx.Client(trust_env=False)`):**
  - `GET /health` → **`200 OK`**: `{"status":"healthy"}`
  - `GET /` → **`200 OK`**: `{"app":"Special Care 360 API","status":"running","version":"1.0.0","docs":"/docs","allowed_origins":["http://localhost:3000"]}`
  - *(Note: initial `urllib` probe without proxy-bypass hit the sandbox proxy and received `400 Direct IP access is not allowed`.)*

---

### 2. Secrets & Config Scan
- **Scope Scanned:** Working tree (including `backend/.env`, `backend/.env.example`, `frontend/.env.local.example`, `backend/env.local.example`, `nixpacks.toml`, `railway.toml`, `run.sh`, `scripts/`, `.github/workflows/`, `backend/*.py`), `backend/serviceAccountKey.json` presence, `frontend/.next/` webpack output, and **all 1,331 unique non-binary, non-lockfile blobs across all 137 git commits** (`git rev-list --objects --all` + `git cat-file --batch`; `gitleaks` and `trufflehog` were not installed).
- **Presence Checks:** `backend/serviceAccountKey.json`: **False** (never in git history). `JaaS` private key (`.pk`/`.pem`), `Safepay` keys/webhook secret, `SMTP` credentials: **Not present** anywhere in working tree, `backend/.env`, `.next`, or git history.

| Finding (Masked) | Location (File : Line / Blob) | Service | Reaches Browser? | Severity |
| --- | --- | --- | --- | --- |
| `GEMINI_API_KEY=AQ.A...` | `backend/.env:14` (gitignored, untracked) | Google / Gemini API | No (server-only) | Low locally / High if shared |
| `COHERE_API_KEY=cK4m...` | `backend/.env:15` (gitignored, untracked) | Cohere API | No (server-only) | Low locally / High if shared |
| `NEXT_PUBLIC_FIREBASE_API_KEY=AIza...` + `NEXT_PUBLIC_*` | `backend/.env:5-12` (gitignored, untracked) | Firebase Web Config | No (misplaced in `backend/.env`; public client config when in `frontend/.env.local`) | Low (misconfiguration) |
| `Spec...` (`len=16` printed demo password) | `backend/seed_firestore.py:399` (tracked in HEAD & blobs `5b6dc8e1df`, `bfb690daad`, `bdbccc340d`, `9f72b6d41b`) | Demo seed account instruction | No (CLI print only) | Low (rotate if seeded to prod) |
| `Spec...` (`len=16` historical hardcoded password) | `backend/create_parent.py` (historical blob `ecfd2920a3`, commits `045bfbe`..`4e7cc0b`; removed in `4e7cc0b`) | Historical demo script | No | Low (historical; rotate if ever used) |
| `PLACEHOLDER_CREDENTIALS` / `AIza...` (`placeholder`/`dummy`) | `backend/firebase_admin_init.py` (`ffb6abf5a3`), `frontend/lib/firebase-config.ts` (`e5b3c01544`) | Historical template placeholders | No (removed in later commits) | Info (false positive) |
| `frontend/.next` bundle | Built with `ci-placeholder` env vars | Next.js output | Checked (0 real secrets) | None |

- **`NEXT_PUBLIC_*` Audit:** `NEXT_PUBLIC_FIREBASE_{API_KEY,AUTH_DOMAIN,PROJECT_ID,STORAGE_BUCKET,MESSAGING_SENDER_ID,APP_ID,MEASUREMENT_ID}`, `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_BANK_{NAME,ACCOUNT_TITLE,ACCOUNT_NUMBER}`, `NEXT_PUBLIC_JITSI_DOMAIN`. None of these are server-only secrets (`SAFEPAY_SECRET_KEY`, `SAFEPAY_WEBHOOK_SECRET`, `JAAS_PRIVATE_KEY`, `COHERE_API_KEY`, `GEMINI_API_KEY`, `VIDEO_GEMINI_API_KEY`, `SMTP_PASSWORD` remain strictly server-side).

---

### 3. AI Model & Provider Verification
- **Official Model Checks (`ai.google.dev` & `docs.cohere.com`):**
  - `gemini-3.8-flash` (`backend/routers/progress_videos.py:257`, `backend/.env.example:69`, `README.md:175`): **Valid current official Google Gemini Flash model** (`1M` context, `65,536` max output; `gemini-2.0-flash` and `gemini-2.5-flash` are deprecated).
  - `command-r-08-2024` (`backend/routers/ai_insights.py:182, 438, 708`): **Valid Cohere model** (not retired; Cohere retired `command-r-03-2024`).
- **Real AI Code/Doc Mismatches:**
  1. `backend/requirements.txt:10` & `backend/routers/ai_insights.py:11`: imports deprecated `google-generativeai` SDK (`FutureWarning` at startup/test).
  2. `backend/routers/ai_insights.py:147-186`: `GET /ai-insights/abc/{student_id}` requires `GEMINI_API_KEY` (returns `503` if missing) and runs `genai.configure(api_key=gemini_key)`, **but never calls Gemini** — it calls Cohere (`command-r-08-2024` via `COHERE_API_KEY`). Meanwhile `POST /ai-insights/iep/{student_id}` (`lines 427-443`) and `POST /ai-insights/iep/{student_id}/next-goal` (`lines 634-713`) call Cohere directly without checking `GEMINI_API_KEY` (logged as **BUG-07**).
  3. `backend/.env.example:12-13`: falsely states `GEMINI_API_KEY` is required by `POST /ai-insights/iep/{student_id}`.
  4. `README.md:24-31` Tech Stack table omits both Gemini and Cohere (only mentions `VIDEO_GEMINI_API_KEY` at lines 174–182). `docs/Special_Care_360_SRS_Completed.docx` refers generically to `"AI Engine"` / `"AI-Assisted IEP Builder"`, while `docs/SRS.md:54,60` and `CLAUDE.md:66` list `"Gemini / Cohere"`.

---

### 4. Module & SRS Coverage Summary
- **11 vs. 15 Difference:** `docs/Special_Care_360_SRS_Completed.docx` §3.1 lists **11 original clinical/domain features** (ABC Tracker, Early Regression, Goal Conflict Detector, AI IEP Builder, Daily Care Journal, Medication Safety, Tele-Therapy & Home Plan Bridge, Crisis Panic Button, Medical & Seizure Profile, Milestone Tracking, Therapy Timeline). `README.md` (v1.1) counts **15 product modules** by splitting Teletherapy vs. Home Plan Bridge, combining Regression + Progress into Progress Tracking, combining Medical + Care Plan under Student Profiles, and adding Auth, Fees & Billing, Care-Team Messaging, Documents & Reports, Appointment Reminders, Audit Log, and Mobile (PWA).
- **15 README Modules Status:**
  - **Implemented (9):** Daily Care Journal, Panic Alert System, Teletherapy (JaaS/Jitsi + Meet backup), Home Plan Bridge, Progress Tracking, Care-Team Messaging, Audit Log, Mobile (PWA), Student Profiles (except Caregiver onboarding UI gap).
  - **Partial (6):** Auth (`BUG-01` Caregiver unreachable in UI, `BUG-03` `@specialcare360.com` & self-reg mismatch), Medication Safety (background monitor disabled in mock mode), ABC Behavioral Tracker (AI endpoint gated on unused `GEMINI_API_KEY`), Fees & Billing (Safepay unconfigured locally), Documents & Reports (uploads return 503 without Blaze Storage + service account), Appointment Reminders (disabled in mock mode).
- **`FR-3.2.1.1`–`FR-3.2.5.3` (`SRS_Completed.docx`) Status:** 13 Implemented, 2 Partial (`FR-3.2.1.2` dead `GEMINI_API_KEY` gate in `ai_insights.py`; `FR-3.2.5.3` medical profile uses one-shot `getDoc` rather than live `onSnapshot`).

---

### 5. Claims & `docs/SECURITY_TESTING.md` Audit
- **HIPAA Compliance (`SRS_Completed.docx` P40, P104, P117, P137):** Unsupported as formal compliance; `docs/SRS.md` §6 explicitly clarifies implemented controls do not establish HIPAA/FERPA compliance.
- **AES-256 at rest / TLS 1.2+ in transit (`SRS_Completed.docx` P217):** Relies on Google/Firebase & host defaults; no app-level encryption and no production hosting provisioned yet (`docs/DEPLOYMENT.md:4`).
- **Audit Trail (`SRS_Completed.docx` P219):** Implemented (`firestore.rules` append-only `auditLogs`, `frontend/lib/audit.ts`, `backend/audit.py`), best-effort (failures swallowed; views logged once per browser session).
- **Real-time (`P187`, `P214`, `P221`):** Partial — `onSnapshot` is used in `admin`, `admin/alerts`, `fees`, `panic`, `auth-context`, `messaging-api`, `teletherapy-api`, `therapy-timeline-api`, `Sidebar`, `TopBar`; one-shot `getDoc`/`getDocs` is used in `students`, `daily-care`, `abc-tracker`, `home-plan`, `iep-builder`, `documents`, `teletherapy/page.tsx`.
- **5-second panic alert (`P221`):** Verified only in mock-store unit test (`test_safety_delivery.py:156`, `ISOLATED_SAFETY_LATENCY_MS=1.53 ms`, `3012.88 ms` simulated recovery); unmeasured in live Firestore/SMTP (`panic_delivery` polls every `2s` in `main.py:52`, emails every `5s` in `main.py:61`).
- **2–3s dashboard load (`P227`), 1,000+ concurrent users (`P229`), 99.9% uptime (`P220`):** Unsupported / unmeasured (`docs/SRS.md` NFR-8 explicitly says *"Not yet measured"*).
- **`docs/SECURITY_TESTING.md`:** Core controls are real and backed by tests (`test_documents.py`, `test_file_storage.py`, `test_caregiver_access.py`, `qa/rules.test.cjs`, login fix in `page.tsx`), **but** §1 cites stale counts (`"79 + 73 passing"` vs actual `89 passed / 3 skipped` + `69`), §3 cites stale package versions (`python-jose 3.3.0`, `python-multipart 0.0.9`, `fastapi 0.111.0 / starlette 0.37.2` vs `0.141.1 / 1.6.0 / 3.5.0 / 0.0.32`), and `pip-audit` was never executed.

---

### 6. Re-Rating of BUG-02 (Repo Defect vs. Environment Issues)
- **Repo Defect (`BUG-02` — Medium):** `frontend/next.config.ts` omits `turbopack: { root: __dirname }` (and `outputFileTracingRoot`), causing Next.js Turbopack to walk up to an unrelated parent lockfile when present.
- **Environment Issues (Not Repo Bugs):**
  1. Stray `C:\Users\HP\package-lock.json` above workspace causing root inference into `C:\Users\HP\Downloads\src` (`os error 5` in sandbox).
  2. Stale local `frontend/node_modules` (`next@16.2.4` installed vs `16.4.6` in `package.json`/`package-lock.json`).
  3. Windows sandbox `EPERM: operation not permitted, mkdir` during `next build --webpack` static prerender.

---

### 7. Additional Defect Logged in Stage 1b

#### BUG-07 — Dead `GEMINI_API_KEY` Gate in `/ai-insights/abc/{student_id}` & Misleading `.env.example`
- **Severity:** Medium
- **Module:** Backend AI Insights (`backend/routers/ai_insights.py`, `backend/.env.example`)
- **Steps to Reproduce:**
  1. Configure `COHERE_API_KEY` without setting `GEMINI_API_KEY`.
  2. Call `GET /ai-insights/abc/{student_id}` with ≥5 ABC incidents.
- **File / Line:** `backend/routers/ai_insights.py:11, 147-195`, `backend/.env.example:12-17`.
- **Expected vs Actual:**
  - *Expected:* ABC analysis either calls Gemini cleanly when `GEMINI_API_KEY` is checked, or checks only `COHERE_API_KEY` if Cohere is the provider; `.env.example` matches actual endpoint dependencies.
  - *Actual:* Line 147–151 checks `GEMINI_API_KEY` (returning `503` if unset) and configures deprecated `google.generativeai`, then never uses it and calls Cohere `command-r-08-2024` instead. `.env.example:12-13` also falsely claims `POST /ai-insights/iep/{student_id}` requires `GEMINI_API_KEY`.
- **Status:** Open (proposed diff ready; awaiting `"approved"`).

---

## Stage 2 — Backend API Testing, Rules Matrix & Emulator Execution

Date: 2026-12-05 00:36 PKT (`+05:00`)

### 1. Test Environment Separation (Mock Mode vs. Firebase Emulator)

| Suite & Scope | Execution Mode | Real Counts & Timing | Notes |
| --- | --- | --- | --- |
| **Stage 2 Pytest Suite** (`backend/tests/test_pytest_*.py`) | **Mock Mode** (`ALLOW_LOCAL_MOCK=true`, `FakeStore` + `unittest.mock` for Firebase Auth JWT, Cohere/Gemini HTTP, `smtplib`, Safepay HTTP, Firebase Storage blobs) | **88 collected: 84 Passed, 4 Failed** (10.71s / 14.31s) | All 4 failures reflect real source defects logged below (**BUG-08**–**BUG-11**). Replaces **BUG-05** simulation tests by calling real `auth_middleware.py`, `student_access.py`, `routers/auth.py`, and all FastAPI routers directly via `TestClient`. |
| **Backend Coverage (`pytest-cov`) — All vs. Runtime Modules** | **Mock Mode** (same 88-test pytest run) | **59% all files (`--cov=.`: 4,354 stmts, 1,771 missed)** / **64% runtime modules (`2,855` stmts, `1,021` missed)** | **Exact command (all files):** `python -m pytest tests/test_pytest_auth_and_access.py tests/test_pytest_clinical_and_ai.py tests/test_pytest_safety_and_reminders.py tests/test_pytest_payments_teletherapy_files.py --cov=. --cov-report=term-missing -v`<br>**Exact command (runtime modules only, excluding standalone root scripts):** `python -m pytest tests/test_pytest_auth_and_access.py tests/test_pytest_clinical_and_ai.py tests/test_pytest_safety_and_reminders.py tests/test_pytest_payments_teletherapy_files.py --cov=routers --cov=middleware --cov=models --cov=medication_monitor --cov=medication_schedule --cov=appointment_reminders --cov=panic_delivery --cov=audit --cov=file_storage --cov=utils --cov=main --cov=config --cov=firebase_admin_init --cov-report=term`<br>Key module highlights: `auth_middleware.py` 100%, `daily_care.py` 100%, `audit.py` 100%, `models/schemas.py` 100%, `student_access.py` 95%, `medication_monitor.py` 93%, `utils/email_util.py` 91%, `routers/auth.py` 88%, `routers/documents.py` 87%, `routers/regression.py` 83%, `appointment_reminders.py` 80%, `medication_schedule.py` 80%, `routers/abc_tracker.py` 79%, `routers/teletherapy.py` 78%, `routers/panic.py` 74%, `routers/ai_insights.py` 73%, `routers/payments.py` 72%, `routers/students.py` 66%, `routers/progress_videos.py` 59%, `panic_delivery.py` 53%, `routers/therapy_sessions.py` 48%, `routers/therapy_timeline.py` 33%. |
| **Existing Backend `unittest` Suite** (`backend/tests/test_*.py` untouched) | **Mock Mode** (`ALLOW_LOCAL_MOCK=true`) | **92 discovered: 89 Passed, 0 Failed, 3 Skipped** (5.335s) | Kept untouched per rules; 3 emulator tests skipped when `FIRESTORE_EMULATOR_HOST` unset. |
| **Firestore & Storage Rules + Emulator QA Suite** (`qa/rules-matrix.test.cjs`, `qa/rules.test.cjs`, `qa/workflows.test.cjs`, `qa/safety-emulator.test.cjs`) | **Real Firebase Emulators** (Firestore `127.0.0.1:8087` + Storage `127.0.0.1:9199` via `firebase.test.json`, `firebase-tools@13.35.1` in scratch, PyCharm OpenJDK 25.0.4) | **35 Node tests: 35 Passed, 0 Failed** (43.48s total) | Includes **5** new exhaustive matrix tests (`rules-matrix.test.cjs`), **14** `rules.test.cjs`, **14** `workflows.test.cjs`, and **2** `safety-emulator.test.cjs` wrappers executing the **3** formerly-skipped Python emulator tests (`test_safety_emulator.py` [2] + `test_regression_emulator.py` [1], `EMULATOR_PANIC_DELIVERY_MS=4109`, `CONCURRENT_DISPATCH_WALL_MS=4133.55`). |
| **Python Emulator Isolation Re-run** (`test_safety_emulator.py` + `test_regression_emulator.py` across 3 sequential modes: fresh, REST-cleared, un-cleared) | **Real Firebase Firestore Emulator** (`127.0.0.1:8087`) | **Run 1 (Fresh): 3/3 Passed (8.616s)**<br>**Run 2 (REST-cleared): 3/3 Passed (6.278s)**<br>**Run 3 (Dirty back-to-back): 3/3 Passed (6.260s)** | Exported together with pytest + QA cases in `docs/test_cases_backend.csv` (137 rows: 99 Mock, 38 Emulator; 127 Pass / 10 Fail / 0 Not Executed). See §4 below for `409 Transaction lock timeout` classification. |

---

### 2. New Stage 2 Test Files Created (Zero Source Code Modified)
1. `backend/tests/conftest.py`: Mock-mode pytest setup and shared `FakeStore` / `TestClient` fixtures.
2. `backend/tests/test_pytest_auth_and_access.py` (**24 test cases**, calls production `auth_middleware.py`, `student_access.py`, `routers/auth.py`, `routers/students.py`): `/health`, `/`, Bearer header validation, token/slash-UID rejection, missing/pending/disabled/no-center/forged-UID rejection, real `centerId` + role enforcement, `valid_id` boundary/path-traversal checks, assignment limits (`therapistIds` <= 4, `caregiverIds` <= 3), student age boundaries (`0/16` pass, `-1/17` reject), Unicode/Urdu names, optimistic `carePlan` concurrency, caregiver backend gaps.
3. `backend/tests/test_pytest_clinical_and_ai.py` (**26 test cases**): Daily Care (`past/today/future` dates, Urdu & emoji text, duplicate date overwrite, missing date 422, notification failure tolerance); ABC patterns/heatmap (empty & populated); AI insights (`<5` incidents under-threshold, **BUG-07** missing `GEMINI_API_KEY` 503 check on `/ai-insights/abc` even though Cohere is used, Cohere 429/timeout fallback, empty IEP data, malformed Cohere JSON baseline fallback, **BUG-11** `/next-goal` 500 error leak); Regression mastery percentage boundaries (`-1`, `0`, `39`, `40`, `79`, `80`, `81`, `100`, `101`); Therapy Sessions (**BUG-10** `durationMinutes=0` PUT bug, conflict detection) & Therapy Timeline (`start >= end` 422, therapist conflict).
4. `backend/tests/test_pytest_safety_and_reminders.py` (**16 test cases**): Medication monitor **59 / 60 / 61-minute** grace boundary (deterministic missed-dose record, duplicate prevention, placeholder/cursor DB failure); Panic alert fan-out & Firestore defer on failure; Panic SMTP email (missing SMTP config `False`, `OSError` swallowed `False`, MIME base64 HTML-escaping XSS check + Urdu + emoji); Appointment reminders **24h ± 1 min (`1441/1440/1439`)** & **1h ± 1 min (`61/60/59`)**, `0/-10` past skip, send-once idempotency, reschedule window reset, caregiver opt-in; Audit record `500`-char summary truncation & DB write failure tolerance.
5. `backend/tests/test_pytest_payments_teletherapy_files.py` (**22 test cases**): Safepay `to_paisa` (`0.01`, `2500.50`, `99999999.99`, rejects `0`, `-1`, `-0.01`, invalid strings), webhook compact-JSON HMAC signature verification, >64 KiB payload `413`, amount mismatch, already-paid duplicate invoice, Safepay checkout network outage `502`; Teletherapy JaaS RS256 JWT minting & role moderator vs participant claims; Student documents magic-byte + extension checks (PDF/PNG/JPEG/DOCX allowed, mismatch rejected), exact **10 MiB - 1 / exact / + 1** boundaries, empty file, Storage missing 503, Firestore failure cleanup; Progress videos **250 MiB** upload limit, **180s** duration / **12 MiB** compressed output limits, archived activity check, **30-day** retention purge boundaries, mocked Gemini quota/timeout/success.
6. `qa/rules-matrix.test.cjs` (**5 comprehensive suite tests** + `firebase.test.json`): Exhaustive READ/CREATE/UPDATE/DELETE matrix across all 27 Firestore collection paths × 7 actors (`admin`, `teacher`, `therapist`, `parent`, `caregiver`, `pending`, `unauthenticated`) + cross-scope (`p2`, `t2`, `h2`, `a2`), self-service role/status escalation checks, caregiver clinical read-only checks (noting `firestore.rules:46` allows caregiver `careMessages`/`homePlanMessages`/`notifications`), `auditLogs` append-only/web-only checks, and `storage.rules` deny-all checks (`getBytes`, `uploadString`, `deleteObject`) across all 7 actor types.
7. `docs/test_cases_backend.csv` (**137 exported test rows**: 99 Mock pytest (88 Stage 2 + 11 Stage 3) + 35 Emulator QA Node + 3 Emulator Python unit tests; 127 Pass / 10 Fail / 0 Not Executed) with columns `ID, module, technique, input, expected, actual, Pass/Fail, mode`.

---

### 3. Stage 2 Defect & Bug Log (BUG-08 Onward & Consolidated Parent Issue)

#### Parent Issue — Caregiver Role End-to-End (Consolidates `BUG-01`, `BUG-08`, `BUG-09`)
- **Severity:** High (Composite UI + Backend RBAC gap)
- **Summary:** End-to-end support for the 5th role (`caregiver`) is split inconsistently across layers:
  - **`BUG-01` (High — UI Provisioning):** `frontend/app/page.tsx`, `frontend/lib/auth-context.tsx`, `frontend/app/dashboard/admin/page.tsx`, `frontend/lib/firestore-api.ts` provide **no** self-registration or Admin/Parent modal flow to create a `caregiver` account.
  - **`BUG-08` (Low — Backend Auth Router, Re-rated from Medium):** `backend/routers/auth.py:27-28` rejects `"caregiver"` on `POST /api/auth/register` (`400 Invalid role`). *API-contract mismatch with no current UI impact* (frontend does not call `/api/auth/register`).
  - **`BUG-09` (Low — Backend Students Router, Re-rated from Medium):** `backend/routers/students.py:40` blocks approved caregivers on `GET /api/students` (`403`), contradicting `backend/middleware/student_access.py:26-27` and `firestore.rules:18,78`. *API-contract mismatch with no current UI impact* (frontend queries Firestore directly).
- **Frontend Callers & Real User-Facing Impact of `BUG-08` & `BUG-09`:**
  - Verified across all files in `frontend/` that `studentsApi.list` (`GET /api/students`, `frontend/lib/api.ts:28`) and `authApi.register` (`POST /api/auth/register`, `frontend/lib/api.ts:60`) are **not imported or called anywhere** in the frontend (`frontend/lib/firestore-api.ts` and `frontend/lib/auth-context.tsx` read/write Firestore directly; only `POST /api/auth/offboard/{uid}` is called at `firestore-api.ts:963,978`).
  - Therefore `BUG-08` and `BUG-09` have **zero immediate breakage in the active Next.js UI** (which instead hits `BUG-01`), **but** break REST API contract parity for direct API/Swagger/mobile consumers or future frontend calls switching from `firestore-api.ts` to `api.ts`.
- **Status:** Open (`BUG-01`, `BUG-08`, `BUG-09` preserved individually in the ledger).

#### BUG-08 — `POST /api/auth/register` Rejects `"caregiver"` Role (`400 Invalid role`) *(Child of Parent Issue: Caregiver Role End-to-End)*
- **Severity:** Low *(Re-rated from Medium in Stage 3: API-contract mismatch with no current UI impact)*
- **Module:** Backend Auth Router (`backend/routers/auth.py`)
- **Steps to Reproduce:**
  1. Call `POST /api/auth/register` with a valid Firebase ID token and JSON payload specifying `"role": "caregiver"` for an existing `centerId`.
- **File / Line:** `backend/routers/auth.py:27-28`
- **Expected vs Actual:**
  - *Expected:* Accepts `"caregiver"` alongside `"admin"`, `"teacher"`, `"therapist"`, `"parent"`, matching `firestore.rules:64` and SRS/README 5-role model.
  - *Actual:* Returns `400 Bad Request` (`{"detail":"Invalid role"}`) because line 27 checks `if body.role not in ("admin", "teacher", "therapist", "parent"):`.
- **Status:** Open (caught by `test_auth_caregiver_role_supported_in_register_and_profile`).

#### BUG-09 — `GET /api/students` Denies Approved `"caregiver"` Accounts (`403 Forbidden`) *(Child of Parent Issue: Caregiver Role End-to-End)*
- **Severity:** Low *(Re-rated from Medium in Stage 3: API-contract mismatch with no current UI impact)*
- **Module:** Backend Students Router (`backend/routers/students.py`) vs Student Access Middleware (`backend/middleware/student_access.py`)
- **Steps to Reproduce:**
  1. Authenticate as an approved `"caregiver"` assigned in `student.caregiverIds` (`centerId: c1`).
  2. Call `GET /api/students?centerId=c1`.
- **File / Line:** `backend/routers/students.py:40` vs `backend/middleware/student_access.py:26-27` and `firestore.rules:18,78`
- **Expected vs Actual:**
  - *Expected:* Returns the linked child profiles read-only (`authorize_student_data` in `student_access.py:26-27` explicitly supports `caregiver` in `caregiverIds`).
  - *Actual:* Line 40 enforces `require_role(current_user, ["admin", "teacher", "therapist", "parent"])`, rejecting caregivers with `403 {"detail":"Role is not authorized for this action"}`.
- **Status:** Open (caught by `test_students_list_empty_and_caregiver_access`).

#### BUG-10 — `PUT /api/therapy-sessions/{session_id}` Silently Accepts `durationMinutes=0`
- **Severity:** Medium
- **Module:** Backend Therapy Sessions Router (`backend/routers/therapy_sessions.py`)
- **Steps to Reproduce:**
  1. Call `PUT /api/therapy-sessions/{session_id}` as an authorized therapist with `{"durationMinutes": 0}`.
- **File / Line:** `backend/routers/therapy_sessions.py:352`
- **Expected vs Actual:**
  - *Expected:* Rejects zero/non-positive session duration with `422 Unprocessable Entity` (and validates schedule duration cleanly).
  - *Actual:* Line 352 evaluates `new_duration = body.durationMinutes or session.get("durationMinutes", 45)`, treating `0` as falsy, reusing the previous duration for conflict checks, writing `durationMinutes: 0`, and returning `200 OK` (`{"message":"Session updated successfully."}`).
- **Status:** Open (caught by `test_therapy_session_update_zero_duration_rejected`).

#### BUG-11 — `POST /ai-insights/iep/{student_id}/next-goal` Leaks Raw Exception in HTTP `500` on AI Provider Outage
- **Severity:** Low
- **Module:** Backend AI Insights (`backend/routers/ai_insights.py`)
- **Steps to Reproduce:**
  1. Trigger `POST /ai-insights/iep/{student_id}/next-goal` while `request_cohere` raises a timeout/provider exception.
- **File / Line:** `backend/routers/ai_insights.py:749-750`
- **Expected vs Actual:**
  - *Expected:* Either returns a structured clinical fallback (like `GET /ai-insights/abc/{student_id}` and `POST /ai-insights/iep/{student_id}`) or returns `502`/`503` without exposing internal exception strings.
  - *Actual:* Catches `Exception as e` and raises `HTTPException(status_code=500, detail=f"Failed to generate next goal: {str(e)}")`.
- **Status:** Open (caught by `test_ai_abc_and_iep_mocked_provider_failures_and_empty_student`).

### 4. Stage 2 Observations (Informational / Policy Alignment)
- **Caregiver Permissions Nuance in `firestore.rules`:** `qa/rules-matrix.test.cjs` confirms caregivers are denied all writes across all 12 clinical, journal, ABC, panic, invoice, home-plan-log, and therapy-session collections, while `firestore.rules:45-46, 152, 216, 250` explicitly permit linked caregivers to send `careMessages`, `homePlanMessages`, and `care_team_message`/`student_document` notifications (plus append-only `web` `auditLogs`). Document clearly in defense/SRS whether caregiver read-only means "clinical read-only + care-team messaging".
- **Pre-Stage-3 Isolation Diagnosis (`TEST-ISSUE` vs Product Bug for `409 Transaction lock timeout`):**
  - Re-ran `test_safety_emulator.py` + `test_regression_emulator.py` across 3 consecutive runs in an isolated emulator (`run1_fresh`, `run2_cleared` via `DELETE .../documents`, `run3_dirty` without REST clear): **all 3 runs passed 3/3 (8.616s, 6.278s, 6.260s)**; the `409 Transaction lock timeout` did **not** reproduce.
  - **Classification:** **`TEST-ISSUE` (test harness contention / unisolated sequential execution)**, **not** a functional defect in `panic_delivery.py` or `medication_monitor.py`. Evidence: (1) `test_safety_emulator.py:17,25,42` reuses hardcoded doc paths (`panicAlerts/alert`, `students/s1/medicationAdministrations/dose`) with 4 concurrent writers (`max_workers=4`), unlike `test_regression_emulator.py:14` (`uuid` student ID + `max_workers=2`), so running right after heavy 35-test JS matrix + `safety-emulator.test.cjs` load in the same emulator triggered Firestore Emulator pessimistic lock contention past Google SDK's default 5-attempt cap; (2) in production code, `panic_delivery.py:71` catches the `409` and safely leaves the alert deferred (`deliveryStatus="pending"`), whereas `test_safety_emulator.py:35` strictly asserts all 4 concurrent calls return `'delivered'`.

---

## Stage 3 — Follow-Ups, Code Quality, HIPAA Security & Performance Audit

Date: 2026-12-05 01:26 PKT (`+05:00`)

### 0. Stage 2 Follow-Ups
1. **Panic Alert Retry Sweeper (`backend/main.py:46-52, 84-93`; `backend/panic_delivery.py:71-142`):**
   - **Verified retry exists in live/emulator Firestore mode:** `main.py:89` launches `_panic_delivery_loop` every **2 seconds**, calling `panic_delivery.process_pending_alerts()` (`panic_delivery.py:101-113`) for `deliveryStatus in ["pending", "retry"]` once `now >= retryAt` (exponential backoff `min(30, 2 ** min(attempts, 5))`s). Separate `_panic_email_loop` (`main.py:55-61`, `panic_delivery.py:116-142`) polls every **5 seconds**.
   - **Proven via test** (`test_panic_retry_sweeper_recovers_pending_and_retry_after_409_contention` in `backend/tests/test_pytest_stage3_security_and_retry.py`): transient `Aborted("409")` transitions `pending -> retry` (`+2s`), total commit failure keeps `pending` durable, and `process_pending_alerts` delivers once contention clears with zero duplicate notifications. *Note:* In placeholder mode (`is_placeholder_mode() == True`), `main.py:84` disables all 5 background loops.
2. **Dead / Unused Backend Endpoints & `frontend/lib/api.ts` Wrappers:**
   - **100% of named API objects in `frontend/lib/api.ts`** have **zero callers** outside `api.ts`: `studentsApi` (`lines 27-36`), `dailyCareApi` (`lines 38-42`), `abcApi` (`lines 44-49`), `panicApi` (`lines 51-57`), `authApi` (`lines 59-63`), `therapyTimelineApi` (`lines 65-85`). Only the base axios `api` instance (`line 5`) is imported.
   - **Unused backend REST endpoints (31 of 53 router endpoints uncalled by frontend):**
     - `backend/routers/students.py`: all 8 (`GET /api/students` L35, `POST` L62, `PUT /{id}` L90, `GET /{id}` L111, `GET /{id}/medical` L126, `PUT /{id}/medical` L138, `GET /{id}/careplan` L154, `PUT /{id}/careplan` L166)
     - `backend/routers/daily_care.py`: all 3 (`POST` L12, `GET /{id}/journal/{date}` L49, `GET /{id}/history` L64)
     - `backend/routers/abc_tracker.py`: all 4 (`POST /incidents` L14, `GET /incidents/{id}` L31, `GET /patterns/{id}` L54, `GET /heatmap/{id}` L136)
     - `backend/routers/auth.py`: 3 of 4 (`POST /register` L14, `POST /profile` L56, `GET /me` L101; only `offboard/{uid}` L114 is called)
     - `backend/routers/panic.py`: 2 of 3 (`GET /alerts` L41, `PUT /alerts/{id}/resolve` L52; only `POST /alert` L14 is called)
     - `backend/routers/therapy_sessions.py`: all 5 (`GET` L157, `POST` L215, `GET /{id}` L279, `PUT /{id}` L307, `DELETE /{id}` L378)
     - `backend/routers/therapy_timeline.py`: all 6 (`POST /check-conflict` L199, `POST /sessions` L224, `GET /sessions` L343, `GET /sessions/{id}` L415, `PUT /sessions/{id}` L443, `DELETE /sessions/{id}` L534)
     - *(Note: `POST /api/payments/safepay/webhook` at `payments.py:262` is server-to-server Safepay callback, intentionally uncalled by browser.)*
3. **Re-rating `BUG-08` & `BUG-09`:** Lowered to **Low** (API-contract mismatches with no current UI impact).

---

### 1. Code Quality Audit & Score

| Tool / Check | Target | Real Output | Key Findings |
| --- | --- | --- | --- |
| **ESLint (`npm run lint`)** | `frontend/` | **0 errors, 22 warnings** | 20 `react-hooks/set-state-in-effect`, 1 unused import (`UserCheck` in `admin/page.tsx:38`), 1 `exhaustive-deps` (`TherapySessionModal.tsx:117`). |
| **`tsc --noEmit`** | `frontend/` | **Passed (0 errors)** | Strict TS compiles cleanly; **0** `: any` / `as any` casts and **0** `console.log(` calls across all TS/TSX files. |
| **`flake8` (`--max-line-length=120`)** | `backend/` runtime | **216 warnings/errors** | 105 `E501` (>120 chars), 36 `E221`, 25 `E302`, 20 `E128`, 5 `F401` unused imports (`EmailStr`/`datetime` in `models/schemas.py:3-4`, `List`/`Query` in `regression.py:4,6`), 5 `F841` unused locals (`role`/`uid` in `students.py:43-44`, `e` in `firebase_admin_init.py:162`). |
| **`pylint`** | `backend/` runtime | **Rated `9.18/10`** | Duplicate-code (`R0801`) between `therapy_sessions.py:142-165` and `therapy_timeline.py:185-204`; closure-in-loop warning `W0640` in `panic_delivery.py:130,134`; broad `Exception` catches. |
| **`radon cc` & `radon mi`** | `backend/` runtime | **Avg CC `C (19.96)`** across 26 blocks `>=C` | Worst complexity: `ai_insights.py:generate_iep_goals` = **F (75)**, `medication_monitor.py:check_missed_medication_doses` = **E (35)**, `therapy_timeline.py:update_therapy_session` = **E (32)**, `panic_delivery.py:dispatch_alert` = **D (29)**, `abc_tracker.py:get_patterns` = **D (21)**. MI: `ai_insights.py` **B (15.15)**; all others **A** (`21.18–100.00`). |
| **`vulture` (`--min-confidence 80`)** | `backend/` runtime | **1 finding** | `models/schemas.py:3: unused import 'EmailStr' (90% confidence)`. |
| **Monoliths, Deps & Error Handling** | `frontend/` + `backend/` | Observed statically | Oversized files: `admin/page.tsx` (2,709 lines), `firestore-api.ts` (1,687), `iep-builder/page.tsx` (1,503), `ai_insights.py` (750), `therapy_timeline.py` (563). Unused frontend dep: `clsx`; backend deps all used. 7 empty `catch {}` blocks (`firestore-api.ts:1396,1410,1423,1442,1456,1471,1617`); 10 swallowed `except ...: pass/continue` in backend; raw error string HTTP leaks in `ai_insights.py:750` & `therapy_timeline.py:85`. |
| **SRS Architecture & Residue (Advisory)** | Repo vs `docs/SRS.md` | **Matches v1.1 architecture with legacy clutter** | Active app follows `Browser -> Firestore (rules)` + `FastAPI -> AI/Safety/Storage/Safepay`, but retains 31 dead REST endpoints, 13 standalone scripts in `backend/` root, Roman Urdu dev note (`admin/page.tsx:2336`), deprecated `google-generativeai` (`ai_insights.py:11`), and `140` `print()` statements in `backend/`. |

- **Code Quality Score: `6.5 / 10`** — *Justification:* Strong type safety (`0` TS errors, `0` `: any`, `0` `console.log`), `pylint 9.18/10`, and sound rules-aligned `v1.1` architecture are dragged down by severe file/function bloat (`2,709`-line admin UI, `CC=75` IEP generator), duplicated uncalled scheduling routers (`therapy_sessions.py` vs `therapy_timeline.py`), 31 dead endpoints + dead `api.ts` wrappers, 13 standalone scripts cluttering `backend/`, `localStorage` fallback catches, and `216` flake8 / `22` ESLint issues.

---

### 2. HIPAA-Oriented Security Testing & Dependency Audit

| Area | Command / Test | Real Outcome |
| --- | --- | --- |
| **Stage 3 Security Pytest Suite** (`backend/tests/test_pytest_stage3_security_and_retry.py`) | `python -m pytest tests/test_pytest_stage3_security_and_retry.py -v` (Mock Mode) | **11 collected: 5 Passed, 6 Failed** (4.16s). Passed: panic retry sweeper, XSS email HTML escaping + header-injection guard, malicious document upload extension/MIME/traversal checks, auth bypass + cross-family IDOR (`students`, `documents`, `videos`, `payments`, `teletherapy`, `offboard`), Safepay webhook forgery/amount-mismatch (`409`)/duplicate replay. Failed (real security bugs): `GET /api/regression/alerts` multi-tenant IDOR (**BUG-12**, 5 test cases) and missing `/medical` audit logging (**BUG-13**, 1 test case). |
| **XSS & Client Storage Inspection** | Static scan + email MIME check | **0** `dangerouslySetInnerHTML`, `innerHTML`, `outerHTML`, `eval(`, `document.write` in `frontend/`. React JSX escapes rendered fields; `email_util.py` escapes HTML. **However**, `firestore-api.ts:1413,1459,1613` caches `regressionAlerts` in unencrypted `localStorage` (**BUG-15**). |
| **Encryption, Headers, URLs, Auth, PWA** | Code + `TestClient` + `next start` probe | **At-rest/TLS:** relies on Google Firebase/GCP & production host defaults (no app-level encryption; hosting unprovisioned). **Signed URLs:** `file_storage.py:22` enforces `LINK_LIFETIME = timedelta(minutes=5)`. **Service Worker (`public/sw.js`):** strictly excludes Firestore/API/signed URLs/pages; caches static assets + `offline.html` only. **CORS (`main.py:117-126`):** echoes only `ALLOWED_ORIGINS` (`http://localhost:3000`, `127.0.0.1:3000`; confirmed untrusted `https://evil.example` gets no `Access-Control-Allow-Origin`). **Gaps:** No CSP header in `next.config.ts`; no FastAPI security headers (`nosniff`, `no-store` except `documents.py:138`); no login/API rate limiting beyond Firebase Auth (`auth/too-many-requests`); weak 8-char password check (`admin/page.tsx:540,701`) and none in `RegisterRequest` schema (**BUG-16**). |
| **`pip-audit`** | `python -m pip_audit -r backend/requirements.txt` | **3 known vulnerabilities in 2 packages:** `python-jose 3.5.0` (`PYSEC-2026-4298`, no fix) and `ecdsa 0.19.2` (`PYSEC-2026-1325`, 2 entries, no fix) — **BUG-14**. |
| **`npm audit`** (`frontend/`) | `npm audit --omit=dev` & `npm audit --json` | **Production (`--omit=dev`): 5 High** (`@grpc/grpc-js <=1.13.5` under `@firebase/firestore`/`firebase`, `websocket-driver <=0.8.1`). **All deps: 17 total (1 Critical `cross-spawn`, 9 High, 7 Moderate)** — **BUG-14**. *(First time actually executed; contradicts `docs/SECURITY_TESTING.md` stale claims.)* |

---

### 3. Performance Measurement & Concurrency Benchmarks

**Environment & Hardware:** Windows 11 (`10.0.26200-SP0`), `Intel64 Family 6 Model 142 Stepping 12`, **8 logical CPUs** (`GetPhysicallyInstalledSystemMemory` unavailable/0 via sandboxed ctypes), Python `3.14.4`, Node.js `v24.14.1`.

1. **Frontend Bundle Size per Route (`npx next build --webpack`, Next.js `16.2.4` installed):**
   - **Total static JS/CSS:** 55 files, `2,425.8 KiB` raw / `730.3 KiB` gzipped. Shared core chunk `9496-*.js`: `471.5 KiB` raw (`142.3 KiB` gzip).
   - **Largest route JS chunks (route-specific `.next/static/chunks/app/`):** `/dashboard/admin` `89.6 KiB` raw (`16.6 KiB` gzip), `/dashboard/students` `79.6 KiB` (`19.5 KiB` gzip), `/dashboard/iep-builder` `42.4 KiB` (`11.6 KiB` gzip), `/dashboard/therapy-timeline` `42.2 KiB` (`10.3 KiB` gzip), `/dashboard/abc-tracker` `35.3 KiB` (`8.8 KiB` gzip), `/dashboard/daily-care` `33.5 KiB` (`9.1 KiB` gzip), `/dashboard/home-plan` `33.0 KiB` (`9.5 KiB` gzip), `/dashboard/teletherapy` `29.9 KiB` (`9.2 KiB` gzip), `/dashboard/fees` `20.3 KiB` (`5.9 KiB` gzip), `/dashboard/documents` `18.1 KiB` (`6.2 KiB` gzip), `/` `17.7 KiB` (`6.4 KiB` gzip), `/dashboard/panic` `13.4 KiB` (`4.0 KiB` gzip), `/dashboard/messages` `9.0 KiB` (`3.8 KiB` gzip).
2. **Frontend Page Load & Headless Chrome Lighthouse (`next start -p 3015` on `127.0.0.1:3015`):**
   - **HTTP server response (HTML shell):** `/` cold `7.79ms` / warm p50 `3.10ms`; `/offline.html` `4.39ms` / `2.37ms`; `/dashboard/students` `8.29ms` / `2.89ms`; `/dashboard/admin` `8.95ms` / `3.14ms`; `/dashboard/iep-builder` `7.97ms` / `2.72ms`; `/dashboard/panic` `9.93ms` / `2.85ms`; `/dashboard/fees` `7.74ms` / `2.73ms`. (Unauthenticated static/shell delivery only; authenticated client Firestore hydration not timed in browser.)
   - **Lighthouse (`http://127.0.0.1:3015/`, headless Chrome, mobile throttling):** **Performance `83`**, **Accessibility `100`**, **Best Practices `100`**, **SEO `100`** *(Lighthouse v12+ removed standalone `pwa` category; `manifest.webmanifest` HTTP `200` and `/sw.js` present)*. Metrics: `FCP = 1.8 s`, **`LCP = 3.9 s`** (**exceeds 2–3s target — BUG-19**), `TBT = 240 ms`, `CLS = 0`, `Speed Index = 1.8 s`, `TTI = 4.1 s`.
3. **Backend Single-Endpoint Latency (25 sequential HTTP calls each, live `uvicorn` + `FakeStore`, `127.0.0.1:8017`):**
   - `GET /health`: `p50=0.99ms`, `p95=1.37ms` | `GET /api/students?centerId=c1`: `p50=1.69ms`, `p95=2.48ms` | `GET /api/students/s1/medical`: `p50=1.70ms`, `p95=2.39ms` | `POST /api/daily-care`: `p50=1.79ms`, `p95=2.52ms` | `GET /api/abc/patterns/s1`: `p50=1.45ms`, `p95=1.98ms` | `GET /api/regression/alerts?centerId=c1`: `p50=1.83ms`, `p95=2.48ms` | `GET /api/payments/config`: `p50=1.49ms`, `p95=2.35ms` | `GET /api/teletherapy/token?sessionId=ts1` (Jitsi): `200 OK` (mocked).
4. **Firestore Emulator Query & Panic Latency (`127.0.0.1:8087`, synthetic 15-student dataset):**
   - `students where centerId==c1`: `p50=8.83ms`, `p95=11.51ms`, `max=106.33ms`
   - `dailyCareJournals by studentId`: `p50=4.13ms`, `p95=5.00ms`
   - `abcIncidents by studentId`: `p50=4.11ms`, `p95=4.73ms`
   - `regressionAlerts unresolved`: `p50=7.95ms`, `p95=9.70ms`
   - `student + medicalProfile point get`: `p50=7.98ms`, `p95=11.28ms`
   - **Panic-Alert End-to-End Latency vs. 5s SRS Target:** Direct `dispatch_alert` on emulator: `33–89 ms` (`n=5`); 4-thread concurrent emulator test (`test_safety_emulator.py`): `2,062–4,289 ms`. Both are **under 5,000 ms in local emulator**, **but** real production adds `_panic_delivery_loop` `0–2s` polling (`main.py:52`) + cloud Firestore WAN RTT + `_panic_email_loop` `0–5s` SMTP polling + live SMTP handshake, which remain **untested** against production Firebase/SMTP.
5. **Concurrent HTTP Load Test (`20` and `50` Concurrent Requests, 10s each):**
   - **Blocker note on `locust`:** `locust 2.48.0` failed on Windows (`ImportError: DLL load failed while importing _gevent_c_semaphore: An Application Control policy has blocked this file`). Substituted a pure-Python `httpx` + `ThreadPoolExecutor` concurrent runner against single-worker `uvicorn` + `FakeStore`:
     - **20 concurrent clients (10.02s):** `6,233` requests, **`622.3 RPS`**, **`0` errors**, `p50=30.54ms`, `p95=36.29ms`, `p99=49.61ms`, `max=131.50ms`.
     - **50 concurrent clients (10.09s):** `5,127` requests, **`508.2 RPS`**, **`0` errors**, `p50=74.87ms`, `p95=94.45ms`, `p99=130.92ms`, `max=190.67ms`.
   - **Scope disclaimer:** **1,000 concurrent users was NOT tested.** AI endpoints (Cohere/Gemini), SMTP, Safepay HTTP, video FFmpeg transcoding, and production Cloud Firestore contention were not load-tested.

---

### 4. Stage 3 Defect & Bug Log (BUG-12 Onward)

#### BUG-12 — Multi-Tenant Cross-Centre & Cross-Family IDOR in `GET /api/regression/alerts`
- **Severity:** Critical
- **Module:** Backend Regression Alerts (`backend/routers/regression.py`)
- **Steps to Reproduce:**
  1. Seed `regressionAlerts/ra_c2` belonging to `centerId="c2"` and `studentId="s_other"`.
  2. Authenticate as an approved parent `p1` in `centerId="c1"`.
  3. Call `GET /api/regression/alerts?centerId=c2` (or omit `centerId` / pass `center-001`).
- **File / Line:** `backend/routers/regression.py:175-199` (especially lines `182, 187, 192`)
- **Expected vs Actual:**
  - *Expected:* Rejects `"parent"` role (matching `firestore.rules:221`), requires `centerId == user["centerId"]` (`403` otherwise), and scopes results to the caller's assigned students (`authorize_student_data`).
  - *Actual:* Line 182 permits `"parent"`, line 187 streams all `regressionAlerts` across every centre without checking `user["centerId"]`, and line 192 explicitly ignores `centerId` mismatches when `centerId in ("center-001", "demo-center-001")`, returning HTTP `200` with Center 2's private alert `ra_c2`.
- **Status:** Open (caught by `test_nosql_and_sql_injection_strings_and_cross_center_alerts_idor` and `test_regression_alerts_leaks_other_center_and_allows_parent`).

#### BUG-13 — Backend Medical Endpoints (`GET`/`PUT /api/students/{student_id}/medical`) Write Zero Audit Logs
- **Severity:** Medium
- **Module:** Backend Students / HIPAA Audit Trail (`backend/routers/students.py`, `frontend/app/dashboard/students/page.tsx`)
- **Steps to Reproduce:**
  1. Call `GET /api/students/s1/medical` and `PUT /api/students/s1/medical` as an approved therapist (`test_backend_medical_read_and_write_audit_log_gap`).
  2. Inspect `auditLogs` collection.
- **File / Line:** `backend/routers/students.py:125-150`; secondary UX nuance in `frontend/app/dashboard/students/page.tsx:94,113` and `frontend/lib/audit.ts:82-89`
- **Expected vs Actual:**
  - *Expected:* Every backend access and mutation of sensitive child medical profiles writes an immutable `auditLogs` entry via `record_audit`.
  - *Actual:* `GET` and `PUT /api/students/{id}/medical` record **0** `auditLogs` entries (`backend/routers/students.py` never imports `record_audit`). In the frontend, `students/page.tsx:113` also pre-fetches `medicalProfile` as soon as a student row is clicked (logging only `student.view.overview` until the `Medical` tab is opened), and `audit.ts:82-89` deduplicates view audits once per session.
- **Status:** Open (caught by `test_backend_medical_read_and_write_audit_log_gap`).

#### BUG-14 — Vulnerable Dependencies Flagged by `pip-audit` & `npm audit` (Contradicts `SECURITY_TESTING.md`)
- **Severity:** High
- **Module:** Backend & Frontend Dependencies (`backend/requirements.txt`, `frontend/package.json`)
- **Steps to Reproduce:**
  1. Run `python -m pip_audit -r backend/requirements.txt`.
  2. Run `npm audit --omit=dev` and `npm audit --json` in `frontend/`.
- **File / Line:** `backend/requirements.txt:3-4` (`python-jose`, `ecdsa` via `python-jose`), `frontend/package.json` (`firebase` -> `@firebase/firestore` -> `@grpc/grpc-js`), `docs/SECURITY_TESTING.md` §3
- **Expected vs Actual:**
  - *Expected:* Actively maintained, CVE-free cryptographic and transport dependencies (`PyJWT` instead of unmaintained `python-jose`).
  - *Actual:* `pip-audit` reports **3 vulnerabilities in 2 packages** (`python-jose 3.5.0` `PYSEC-2026-4298`, `ecdsa 0.19.2` `PYSEC-2026-1325`, no fixes available); `npm audit --omit=dev` reports **5 High** (`@grpc/grpc-js <=1.13.5`, `websocket-driver <=0.8.1`), and full `npm audit` reports **17 total (1 Critical `cross-spawn`, 9 High, 7 Moderate)**.
- **Status:** Open.

#### BUG-15 — Clinical Regression Alerts Cached in Unencrypted Browser `localStorage`
- **Severity:** Medium
- **Module:** Frontend Privacy & Storage (`frontend/lib/firestore-api.ts`)
- **Steps to Reproduce:**
  1. Inspect `regressionDb` methods in `frontend/lib/firestore-api.ts`.
- **File / Line:** `frontend/lib/firestore-api.ts:1413, 1459, 1608-1613` (plus silent `catch {}` at `1396, 1410, 1423, 1442, 1456, 1471, 1617`)
- **Expected vs Actual:**
  - *Expected:* Consistent with `public/sw.js` ("so a shared or lost device does not hold a copy of a child's records"), child clinical alerts stay in memory/authenticated Firestore only.
  - *Actual:* Reads/writes up to 50 `RegressionAlertDoc` entries (`studentId`, `studentName`, `goalTitle`, `alertLevel`) to unencrypted `localStorage["special_care_regression_alerts"]`, surviving logout on shared centre machines.
- **Status:** Open.

#### BUG-16 — Missing HTTP Rate Limiting, Security Headers (`CSP`, `Cache-Control: no-store` on Clinical APIs), and Weak Password Validation
- **Severity:** Medium
- **Module:** API Gateway & Auth Config (`backend/main.py`, `backend/models/schemas.py`, `frontend/next.config.ts`, `frontend/app/dashboard/admin/page.tsx`)
- **Steps to Reproduce:**
  1. Inspect FastAPI middleware in `backend/main.py`, `RegisterRequest` in `backend/models/schemas.py`, response headers in `next.config.ts`, and admin user creation in `admin/page.tsx`.
- **File / Line:** `backend/main.py:120-126`, `backend/models/schemas.py:10`, `frontend/next.config.ts:5-24`, `frontend/app/dashboard/admin/page.tsx:540,701`
- **Expected vs Actual:**
  - *Expected:* Content-Security-Policy header on frontend, `Cache-Control: no-store` on all clinical JSON APIs, backend endpoint rate limiting, and password complexity rules beyond bare 8-char length.
  - *Actual:* No `Content-Security-Policy` in `next.config.ts`, no API rate-limiter middleware, `Cache-Control: no-store` only on `documents.py:138`, `RegisterRequest.password` accepts any non-empty string, and admin forms check only `length >= 8`.
- **Status:** Open.

#### BUG-17 — 31 Dead Backend REST Endpoints, 6 Unused `api.ts` Exports & Duplicated Scheduling Routers
- **Severity:** Medium
- **Module:** Backend Architecture & Integration (`backend/routers/`, `frontend/lib/api.ts`)
- **Steps to Reproduce:**
  1. Cross-check all 53 routes in `backend/routers/*.py` and all exports of `frontend/lib/api.ts` against `frontend/`.
- **File / Line:** `frontend/lib/api.ts:27-85`; `backend/routers/{abc_tracker,auth,daily_care,panic,students,therapy_sessions,therapy_timeline}.py`
- **Expected vs Actual:**
  - *Expected:* One canonical, maintained API surface aligned with SRS component architecture without duplicate routers.
  - *Actual:* 31/53 router endpoints and all 6 exported wrapper objects in `api.ts` have 0 frontend callers; `therapy_sessions.py` (407 lines) and `therapy_timeline.py` (563 lines) duplicate session scheduling and conflict detection (`pylint R0801`).
- **Status:** Open.

#### BUG-18 — High Cyclomatic Complexity (`F=75`), Raw Error Detail Leak (`therapy_timeline.py:85`), and Untranslated Roman Urdu UI String
- **Severity:** Low
- **Module:** Code Quality (`backend/routers/ai_insights.py`, `backend/routers/therapy_timeline.py`, `frontend/app/dashboard/admin/page.tsx`)
- **Steps to Reproduce:**
  1. Run `radon cc` on `backend/`, inspect `therapy_timeline.py:85`, and inspect `admin/page.tsx:2336`.
- **File / Line:** `backend/routers/ai_insights.py:236` (`CC=75`), `backend/medication_monitor.py:84` (`CC=35`), `backend/routers/therapy_timeline.py:85,443` (`CC=32`, raw `str(err)` in HTTP `422`), `frontend/app/dashboard/admin/page.tsx:2336`
- **Expected vs Actual:**
  - *Expected:* Modular functions with sanitized error details and consistent English UI copy.
  - *Actual:* Extreme monolithic complexity (`CC=75`), internal exception formatting exposed in `therapy_timeline.py:85`, and Roman Urdu dev note (`"Yeh email aur password parent ko unke login ke liye diya ja sakta hai."`) rendered inside the Admin New Parent form.
- **Status:** Open.

#### BUG-19 — Lighthouse Mobile-Throttled LCP (`3.9 s`) Exceeds SRS 2–3s Load Target
- **Severity:** Medium
- **Module:** Frontend Performance (`frontend/app/page.tsx`, `frontend/.next` build)
- **Steps to Reproduce:**
  1. Build `frontend/` (`npx next build --webpack`) and run `npx next start -p 3015`.
  2. Run headless Chrome Lighthouse against `http://127.0.0.1:3015/`.
- **File / Line:** `frontend/app/page.tsx` (`lighthouse_home.json`: `FCP 1.8 s`, `LCP 3.9 s`, `TTI 4.1 s`, `redirects` saving `2,890 ms`, `unused-javascript` `129 KiB`)
- **Expected vs Actual:**
  - *Expected:* Initial view meets the SRS/panel 2–3s load target (`NFR-8`).
  - *Actual:* While raw server SSR/HTML serves in `<10 ms`, simulated mobile 4G Lighthouse measures **Performance `83`** with **`LCP = 3.9 s`** and `TTI = 4.1 s` (exceeding 3s).
- **Status:** Open.

---

## Stage 4a — Playwright E2E (Login + Dashboard Timing) — PARTIAL (user-reported runs; agent did not execute)

Date recorded: 2026-12-06 (this session). Execution status: **not run by agent** (no shell commands run for verification/execution in this turn; user reported login results).

### Artifacts created (not executed by agent)

- `e2e/tests/login.spec.ts` (created earlier this session): Playwright login coverage for all 5 roles (`admin`, `teacher`, `therapist`, `parent`, `caregiver`) using real selectors from `frontend/app/page.tsx` (`#login-email`, `#login-password`, `#login-submit`, role buttons `Admin Login` / `Teacher Login` / `Therapist Login` / `Parent Login` / `Caregiver Login`). Asserts dashboard URL + role landmark and saves screenshots to `e2e/screenshots/login-<role>.png`. Assumes local Firebase emulators + seeded synthetic data (`e2e/seed.mjs`) + frontend running on `http://127.0.0.1:3000` with `NEXT_PUBLIC_USE_FIREBASE_EMULATORS=true`.
- `e2e/tests/dashboard-timing.spec.ts` (created this session, not executed): per role **5 cold runs** (new browser context per run) and **5 warm runs** (reused browser context per role; cookies/localStorage/sessionStorage cleared between runs so login is exercised each time), measures `login_submit_to_landmark_ms` (login submit click -> dashboard landmark visible), plus **1 reload-after-login** measurement per role (`reload_to_landmark_ms`). Prints median and p95 per role/run type to console and writes CSV to `docs/dashboard_timing.csv`. Labeled **local emulators + production build**. Compares against SRS 2–3s dashboard target as **informational only** (test does **not** fail on SRS target). Test timeout set to 15 minutes.

### User-reported login E2E result (not executed/verified by agent)

| Run | Result (user-reported) | Notes |
| --- | --- | --- |
| First run | **4 passed, 1 failed** (5 tests total) | Failure reported as: admin test strict-mode violation — two `<h1>Admin Panel</h1>` elements matched. |
| Second run (after selector changed to `.first()`) | **5 passed (19.8s)** | User reported pass after changing the admin selector to `.first()`. Agent did not observe terminal output, screenshots, or Playwright report artifacts. |

**Honesty note:** These are user-reported results only. The agent did not run Playwright, did not inspect `e2e/screenshots/`, and did not independently verify the pass/fail counts or timing.

### Stage 4 defect

#### BUG-20 — Duplicate "Admin Panel" `<h1>` Rendered on Admin Dashboard (Strict-Mode Locator Ambiguity)
- **Severity:** Low
- **Module:** Frontend layout / admin dashboard (`frontend/components/layout/TopBar.tsx`, `frontend/app/dashboard/admin/page.tsx`, `frontend/app/dashboard/layout.tsx`)
- **Steps to Reproduce (source-supported):**
  1. Open the admin dashboard route (`/dashboard/admin`) in the dashboard layout.
  2. Observe that TopBar renders a page-title `<h1>` from `PAGE_TITLES` and the admin page also renders its own `<h1>`.
  3. Run a Playwright strict locator like `getByRole('heading', { name: 'Admin Panel' })` against the admin dashboard.
- **File / Line:** `frontend/components/layout/TopBar.tsx:20` (`"/dashboard/admin": "Admin Panel"`), `frontend/components/layout/TopBar.tsx:239-241` (`<h1 ...>{pageTitle}</h1>`), `frontend/app/dashboard/admin/page.tsx:953-955` (`<h1 ...>Admin Panel</h1>`), `frontend/app/dashboard/layout.tsx:151-154` (renders `<TopBar />` then page `{children}` in the same layout).
- **Responsive/CSS check (source inspection only):** `frontend/app/globals.css` contains mobile rules hiding `.topbar-user-text` (`@media`, around line 556) but no rule was found that hides the TopBar title `<h1>` or the admin page `<h1>`. Based on source/CSS inspection, **neither heading is hidden by responsive CSS**; both are rendered in the DOM. (Agent did not run the UI to visually confirm.)
- **Expected vs Actual:**
  - *Expected:* A single unambiguous page-level "Admin Panel" heading (or distinct heading roles/text) so accessibility semantics and strict Playwright locators resolve to one element.
  - *Actual:* Two `Admin Panel` `<h1>` headings are rendered (TopBar + admin page content). User-reported Playwright run failed with strict-mode violation until selector was relaxed with `.first()`.
- **Status:** Open.

### Stage 4 timing run
- `e2e/tests/dashboard-timing.spec.ts`: **User-reported PASS (5/5 tests)**. Agent did not run the command and did not observe terminal output; results recorded from user report and from `docs/dashboard_timing.csv` present in workspace.
- Prior user-reported attempts (before fix): **2 runs hung** after printing 5 admin cold runs and warm run 1, then user stopped them. Likely cause (source-verified): `frontend/lib/firebase.ts:13-18` uses `getAuth(app)` with no `setPersistence(...)` override; Firebase Auth web defaults to local IndexedDB persistence. The previous warm-run cleanup cleared cookies/localStorage/sessionStorage but not IndexedDB, so session restored after warm run 1 and login form never appeared. Timing spec was rewritten to "login once + 5 warm reloads in same context" and given explicit 20s action/wait timeouts + append-per-row CSV.

**Dashboard timing results (from `docs/dashboard_timing.csv`, local emulators + production build; informational only, NOT SRS pass/fail):**

| Role | Cold n | Cold median (ms) | Cold p95 (ms) | Warm reload n | Warm reload median (ms) | Warm reload p95 (ms) | SRS 2-3s (info) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| admin | 5 | 758 | 862 | 5 | 380 | 439 | below target |
| teacher | 5 | 1239 | 1347 | 5 | 590 | 707 | below target |
| therapist | 5 | 1255 | 1362 | 5 | 564 | 718 | below target |
| parent | 5 | 1316 | 1390 | 5 | 582 | 700 | below target |
| caregiver | 5 | 1349 | 1411 | 5 | 551 | 703 | below target |

Notes: metric is client-observed UI timing (`login_submit_to_landmark_ms` for cold; `reload_to_landmark_ms` for warm reload). Environment label is local emulators + production build. SRS 2–3s is an informational comparison only; this does not constitute production/SRS performance certification.

---

## Stage 4b — BUG-12 E2E probe (not executed)

Date recorded: 2026-12-06 (this session). Execution status: **Not Executed**.

### (a) Source check — does UI call `GET /api/regression/alerts`?

**Yes (source-confirmed).** The frontend calls `GET /api/regression/alerts` from `frontend/lib/firestore-api.ts`:
- `frontend/lib/firestore-api.ts:1402` — `regressionDb.listUnresolved(...)`: `api.get(\`/api/regression/alerts?centerId=${centerId}&unresolvedOnly=true\`)` (fallback path when Firestore rules/index block direct read)
- `frontend/lib/firestore-api.ts:1448` — `regressionDb.listForStudent(...)`: `api.get(\`/api/regression/alerts?studentId=${studentId}&centerId=${centerId}\`)` (fallback path)

UI call sites using `regressionDb` (which contains those API calls): `frontend/components/students/RegressionAlertsBanner.tsx` (imports/uses `regressionDb.listUnresolved/listForStudent/resolve`), `frontend/app/dashboard/students/page.tsx` (renders `RegressionAlertsBanner`), `frontend/app/dashboard/iep-builder/page.tsx` (imports/uses `regressionDb` + renders `RegressionAlertsBanner`), `frontend/components/students/TherapyTimelineTab.tsx` (imports/uses `regressionDb`).

### (b) Test artifact

- `e2e/tests/bug12.spec.ts` (created, not executed): signs in seeded parent `parent@e2e.test` (center-001) via Firebase Auth emulator REST (`http://127.0.0.1:9099`), then calls backend directly (`http://127.0.0.1:8014`) as `GET /api/regression/alerts?centerId=center-002&unresolvedOnly=true` with that Bearer token. It logs and attaches the **real HTTP status code and response body** to `e2e/screenshots/bug12-response.json` / Playwright attachment. It does not mock the backend.

### Backend emulator-token verification check (source-inspected; running backend NOT inspected)

I did **not** inspect the running backend process (no shell commands). Source inspection indicates:

- `backend/middleware/auth_middleware.py` verifies tokens via `verify_token()` and then loads the user profile from Firestore `users/{uid}`; it requires approved profile with matching center/role.
- `backend/firebase_admin_init.py`:
  - **Placeholder/mock mode** (`ALLOW_LOCAL_MOCK=true` and no `serviceAccountKey.json`): decodes JWT without signature (`jwt.decode(..., verify_signature=False)`) but reads user profiles from local `mock_db.json` via `MockFirestoreClient` (not the Firestore emulator). This means an emulator-issued token for `parent@e2e.test` would **not** find the seeded emulator user profile in `mock_db.json` and would likely fail with **403 "An approved account profile is required"** (or token decode issues) — i.e. it cannot properly validate this emulator-seeded scenario.
  - **Real Firebase Admin mode** (service account/credentials initialized): uses `firebase_auth.verify_id_token(token, check_revoked=True)`. Emulator-issued ID tokens will generally be rejected unless the Admin SDK is configured for emulator use (`FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099`, matching project). Firestore profile lookup also needs `FIRESTORE_EMULATOR_HOST=127.0.0.1:8087` (and matching project such as `GCLOUD_PROJECT=demo-special-care-360`) to see seeded `users/*` / `regressionAlerts/*` in the emulator.

**What is needed before running `bug12.spec.ts` (no source changes):** run the backend against the same Firebase emulators as the seed, with emulator env vars set (example):

- `FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099`
- `FIRESTORE_EMULATOR_HOST=127.0.0.1:8087`
- `GCLOUD_PROJECT=demo-special-care-360`

Also ensure the backend is not in placeholder-mock mode for this probe (placeholder mode reads local `mock_db.json`, not emulator data). The exact startup/credential arrangement depends on your local environment; I did not change source and did not verify runtime.

If the test returns **401 Invalid or revoked token**, that is evidence the running backend cannot verify emulator tokens under its current env/config (not evidence that BUG-12 is fixed). The test still reports the real status/body.




## Stage 4a: Dashboard load timing (run manually, 5/5 tests passed)

| Role | Cold median (ms) | Cold p95 (ms) | Warm reload median (ms) | Warm reload p95 (ms) |
|---|---|---|---|---|
| Admin | 758 | 862 | 380 | 439 |
| Teacher | 1239 | 1347 | 590 | 707 |
| Therapist | 1255 | 1362 | 564 | 718 |
| Parent | 1316 | 1390 | 582 | 700 |
| Caregiver | 1349 | 1411 | 551 | 703 |

On local emulators with a production build and synthetic data (1 student), all measured loads were within the SRS 2-3 s target (maximum 1411 ms). n=5 per role and condition, so p95 equals the slowest run. Cold = login submit to dashboard landmark visible in a new browser context (not a pure page load). Warm = dashboard reload after login. Not tested on a real network, production Firebase or large data sets.

An earlier version of the timing script hung on warm runs and was corrected before this run.
Raw data: docs/dashboard_timing.csv

## Stage 4a: BUG-12 confirmed by direct API call (Critical, Open)
Run manually on local emulators with synthetic data. A parent of center-001 (parent@e2e.test) called GET /api/regression/alerts?centerId=center-002&unresolvedOnly=true on the backend (port 8014) and received HTTP 200 with the alert of a center-002 student (id alert-c2). Expected: access denied.
The UI references this endpoint as a fallback call (frontend/lib/firestore-api.ts); the leak was NOT reproduced through the UI.
The Playwright probe shows "1 passed" because it only records the response; the security result is a failure.
A Node assertion (UV_HANDLE_CLOSING) was printed after the probe wrote its output.
Evidence: docs/bug12-response.json

## Stage 4a: Panic alert latency - Not Executed yet
e2e/tests/panic.spec.ts did not reach the measurement. Attempt 1: frontend not running (connection refused). Attempt 2: receiver was still on Admin Panel. Attempt 3: reached /dashboard/admin/alerts but the test selector for the "All" button found no element. No latency was measured; no app bug is concluded.

## Stage 4a: Panic alert latency measured (10/10 runs passed, run manually)
This supersedes the earlier "Not Executed yet" note.
Teacher triggers via UI; admin sees the alert on /dashboard/admin/alerts. Click to receiver visible: median 1253.5 ms, p95 1993 ms, max 1993 ms (SRS 5000 ms), local emulators, synthetic data. Email delivery and real network not tested.
Observation (investigation pending): in all 10 runs the sender saw "Alert Recorded - Delivery Unconfirmed", so backend notification delivery was not confirmed to the user.
Earlier failed attempts were caused by the frontend not running and by test navigation/selector errors. Whether direct URL navigation to dashboard pages redirects elsewhere still needs a manual check.
Raw data: docs/panic_latency.csv

## Stage 4a follow-up: "Delivery Unconfirmed" explained (not a delivery failure)
Firestore emulator check after the run: 10/10 panicAlerts documents had deliveryStatus "delivered", no deliveryError. Stored deliveryLatencyMs: min 2261, median 2841, max 3595 (all under 5000 ms). Local emulators only.
The test read the sender heading as soon as it first appeared, before delivery status was updated. A later change of the heading on screen was not verified.
Open observation (not confirmed): the frontend panic request has a 2000 ms timeout, shorter than the stored delivery latencies, so the browser request may be aborted while the backend completes.

## Stage 4b: BUG-21 (High, Open) - Daily Care Journal cannot be opened for a day with no journal
Local emulators, synthetic data, fresh emulator state and seed. Teacher (teacher@e2e.test) opens Daily Care: page shows "Daily care data could not be loaded", journal form (#journal-notes) never appears.
Direct REST check with the teacher token: GET dailyCareJournals/2026-12-06_s1 (no such document) returned HTTP 403, while GET students/s1 was allowed.
Cause (from source, not yet confirmed in the browser Console): firestore.rules line 126 `allow read: if record(resource.data)` is evaluated on a document that does not exist, and frontend dailyCareDb.get (firestore-api.ts line 345+) reads that document directly with getDoc. Create path was not tested because the form never loads.
Expected: teacher can open an empty day and create the first journal.
Evidence: e2e/tests/journal.spec.ts failure at #journal-notes. Fix deferred to Stage 5.

## Stage 4b: ABC Tracker e2e - PASSED (run manually, 1/1, 22.3 s)
Local emulators, synthetic data. Teacher logged an ABC incident for E2E Student One; parent and caregiver could not create one; admin could see it. This check is at UI level (see test file for exact assertions).

## Stage 4b: Medication e2e - PASSED (run manually, 1/1, 21.5 s)
Local emulators, synthetic data (seed.mjs then seed-medication.mjs: one 09:00 dose for E2E Student One). Teacher: "Not given" without a reason was rejected with the expected message; "Record given" succeeded. Parent and caregiver saw the status read-only with no record controls. UI level only; rules-level denial is covered by the rules matrix. Note: seed.mjs clears emulator data, so earlier ABC and panic documents were removed from the emulator (evidence is in commits and CSVs).

Visual check (parent, Students, 375 px, docs/screenshots/resp-parent-Students-375.png): overflow confirmed. Long teacher/therapist IDs run outside their boxes, the profile tab bar is cut off at the right, and the parent sees raw user IDs instead of teacher/therapist names. Empty DOB/age/diagnosis fields come from sparse seed data and are not logged as bugs.

Visual check of 2 more screenshots at 375 px: Admin Panel has its tab bar cut off on the right ("Audit Log" clipped), Low severity, rest of the page is fine. Teacher Documents & Reports shows no visible cut-off although the script flagged overflow, so that flag is unconfirmed. Summary: 22 of 135 combinations flagged by the script; 3 checked visually (2 confirmed cut-off, 1 not confirmed).

## Stage 4c: Responsive and axe sweep - completed (run manually, 5/5 tests, 135 rows)
Local emulators, production build, synthetic data (1 student). 5 roles x sidebar pages x widths 375/768/1440 px. The test records findings and does not fail on them (the 5 passes only mean the sweep completed). Data: docs/a11y_responsive.csv, screenshots: docs/screenshots/resp-*.png.
Horizontal overflow flagged in 22 of 135 combinations, mostly at 375 px. Axe (WCAG 2.1 A/AA): select-name (critical) 12 rows, label (critical) 12 rows, color-contrast (serious) 18 rows, recurring on IEP Builder, Daily Care and Dynamic Therapy Timeline.
Limits: automated axe finds only part of the problems; no manual keyboard or screen-reader test; only sidebar pages. Bugs will be logged from the CSV in Stage 5.

## Stage 4d (part 1): login failure scenarios (run manually, 3/3 observation tests)
Local emulators, synthetic data. Wrong password: message "Incorrect email or password." shown, form stays, no crash. Empty form and invalid email format: blocked by native browser validation, no request sent. The test's toast selector missed the message (flag false) although the page text contains it. Backend-down and Firestore-down scenarios not yet run.

## Stage 4d (part 2): backend down, panic alert (run manually, 1/1 observation test)
Local emulators, synthetic data, backend stopped. Alert was written to Firestore; sender saw heading "Alert Recorded - Delivery Unconfirmed", the text "Notification delivery is pending or unavailable. Contact staff directly now...", and a toast "Alert recorded. Delivery pending - contact staff directly." No crash; Send Another and Back to Dashboard stayed available. Test flags student_visible and confirmation_heading_visible were false although the page text shows both (selector weakness). Not tested: whether the heading changes later when the backend returns.

## Stage 4d (part 3): Firestore/Auth emulator stopped (run manually, 1 observation test)
Local emulators stopped (Auth and Firestore run in the same emulator process, so this was not a Firestore-only outage). Teacher login did not reach /dashboard/students within 20 s; the user stayed on the login page and no error message was visible (screenshot fail-firestore-down-students.png). Candidate finding (Medium, UX): silent failure when services are unreachable; cause in source not yet checked. The students-page error state was therefore not observed.

## Stage 5 (batch 1): BUG-12 fixed and verified (local emulators, synthetic data)
backend/routers/regression.py: GET /api/regression/alerts now returns 403 on centre mismatch and scopes alerts to the caller's centre; parents and caregivers only get linked children's alerts. Before (tag before-fixes): pytest 178 pass/10 fail/3 skip; probe HTTP 200 with centre-002 alert. After: 183 pass/5 fail/3 skip; probe HTTP 403 "Centre mismatch" (docs/bug12-response-after-fix.json). Remaining failures: BUG-08, 09, 10, 11, 13. Residual: demo-centre skip remains in student_access.py and save_observation.
