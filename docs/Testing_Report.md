# Special Care 360 — Testing Report

> **Note (7 Dec 2026):** the caregiver role was removed from the application after these tests ran.
> Caregiver results below are kept as a historical record of what was tested at the time.

## Cover

| Field | Details |
|---|---|
| Project | Special Care 360 |
| Document | Testing Report (QA / V&V evidence summary) |
| Team | Amna Sajjad (22F-3347), Aqsa Ijaz (22F-3615), Ayesha Liaqat (22F-3400) |
| Supervisor | Mr. Mughees Ismail |
| Institution | FAST-NUCES Chiniot-Faisalabad |
| Report date | 2026-12-06 (assembled from repository evidence available in this workspace) |
| Source evidence (only) | `docs/TEST_PROGRESS.md`, `docs/traceability_matrix.md`, `docs/integration_matrix.md`, `docs/test_cases_backend.csv`, `docs/dashboard_timing.csv`, `docs/panic_latency.csv`, `docs/a11y_responsive.csv` (plus source-file references recorded inside those documents) |

**Evidence rule:** This report uses only numbers and outcomes found in the source files listed above. Where a number is missing, it is recorded as **not measured**. Bugs are marked **Open** unless a source file explicitly shows them fixed.

**Baseline note:** All test results and bug statuses in this report refer to the repository state at commit `dd5c936` (tag `before-fixes` plus the BUG-12 fix `8491adc`). Later upstream commits (e.g. `7bfccf1` "Scope regression alerts to the caller's centre or family", account creation API, audit of record views, rate limiting, security headers, WCAG fixes) are claimed to address some listed findings; they were **NOT re-tested** in this report. BUG-12 was also fixed independently upstream.

## 1. Executive Summary

- **Backend automated tests (Stage 2/3 reconciliation, real run recorded):** `python -m pytest -q` (mock mode) = **191 tests collected; 178 passed, 10 failed, 3 skipped** (12.85s). The 10 failures map to recorded defects (BUG-08, BUG-09, BUG-10, BUG-11, BUG-12, BUG-13). The 3 skips are emulator-dependent tests (`test_safety_emulator.py` [2] + `test_regression_emulator.py` [1]) when `FIRESTORE_EMULATOR_HOST` is unset.
- **Stage 2 pytest suite:** 88 tests collected: **84 passed, 4 failed** (14.31s / 10.71s recorded runs). **Stage 3 pytest suite:** 11 tests collected: **5 passed, 6 failed**.
- **Emulator QA suite (Stage 2):** 35 Node tests: **35 passed, 0 failed** (43.48s total), including 5 rules-matrix, 14 rules, 14 workflows, 2 safety-emulator wrappers (covering 3 Python emulator tests).
- **Backend CSV evidence (`docs/test_cases_backend.csv`):** 137 rows total; **127 Pass, 10 Fail, 0 Not Executed**; modes **99 Mock, 38 Emulator**.
- **E2E/UI (Stage 4, user-reported / manually run):** Login 5/5 passed (user-reported, second run). Dashboard timing captured for 5 roles x 5 cold + 5 warm runs (50 timing rows). Panic latency 10/10 runs passed (SRS 5s informational comparison; max 1993 ms); backend-stored Firestore `deliveryLatencyMs` for the 10 alerts: min 2261, median 2841, max 3595 ms, all 10 `deliveryStatus="delivered"` (checked in Firestore emulator). The sender heading showed "Alert Recorded - Delivery Unconfirmed" because the test read it right after sending, so it does not mean delivery failed. ABC Tracker e2e 1/1 passed (22.3 s, manual run). Medication e2e 1/1 passed (21.5 s, manual run). Daily Care journal e2e **not passed / blocked by BUG-21** (form never loaded). BUG-12 probe (`e2e/tests/bug12.spec.ts`) **executed manually**: center-001 parent got HTTP 200 for center-002's alert (`alert-c2`); evidence `docs/bug12-response.json`. Confirmed by direct authenticated API call only; the frontend calls this endpoint in `frontend/lib/firestore-api.ts` (lines 1402 and 1448) but the leak was not tested through the UI (Critical, Open). Failure scenarios **executed manually** (3/3 login observed; backend-down panic observed; Auth+Firestore emulator down observed — see Stage 4).
- **Security/performance audits (Stage 3):** `pip-audit` found 3 known vulnerabilities in 2 packages; `npm audit --omit=dev` found 5 High (17 total including dev). Lighthouse (mobile throttled, home): Performance 83, Accessibility 100, Best Practices 100, SEO 100; LCP 3.9 s (above 2-3 s target). Backend load test (not 1,000 users): 20 concurrent / 10.02s = 6,233 requests, 622.3 RPS, 0 errors; 50 concurrent / 10.09s = 5,127 requests, 508.2 RPS, 0 errors.
- **Accessibility/responsive sweep (`docs/a11y_responsive.csv`):** 135 checks recorded (5 roles x pages-per-role x 3 widths: 375/768/1440). Findings recorded; the test was designed not to fail on findings. Axe WCAG 2.1 A/AA tags used (per source). Violations observed include `select-name` (critical), `label` (critical), `color-contrast` (serious); horizontal overflow (`overflow=true`) observed on multiple pages/widths (see Section 10).
- **Open defects:** 20 defects remain **Open** and **BUG-12 is Fixed (verified)** for `GET /api/regression/alerts` (backend `backend/routers/regression.py`, commit `8491adc`; residual risk noted in Section 6). Highest-severity open item: BUG-21 (High, Daily Care journal cannot open for a missing-journal day). BUG-12 was previously Critical (cross-centre regression-alert IDOR) and is now fixed/verified on the alerts endpoint.
- **Stage 5 batch 1 (regression after BUG-12 fix, manual run, local emulators/mock as per pytest mode):** Before (tag `before-fixes`): `pytest -q` **178 passed, 10 failed, 3 skipped**. After fix: `pytest -q` **183 passed, 5 failed, 3 skipped**; the 5 BUG-12 tests pass; no new failures. Probe after fix: HTTP 403 `{"detail":"Centre mismatch"}` (`docs/bug12-response-after-fix.json`) vs before HTTP 200 returning centre-002 `alert-c2` (`docs/bug12-response.json`). Remaining 5 failures: BUG-08, BUG-09, BUG-10, BUG-11, BUG-13.

## 2. Scope and Methodology

### Scope
- **In scope (evidence present):** Backend API/unit/integration/regression tests (mock mode), Firestore/Storage emulator rules + workflow + safety tests, static/code-quality audits, dependency/security scans, local performance probes (backend latency/load, emulator query latency, frontend build/bundle/Lighthouse), Playwright e2e artifacts/results recorded in `TEST_PROGRESS.md` (login, dashboard timing, panic latency, ABC, medication, BUG-12 probe, failure-scenario run), responsive+a11y sweep CSV, integration matrix, traceability matrix.
- **Out of scope / not executed:** Real Firebase project, real external services (Gemini/Cohere live calls, SMTP delivery, Safepay live checkout/webhook, Jitsi/JaaS live meeting), production deployment/network testing, 1,000-concurrent-user load, full authenticated Lighthouse flows. All Stage 4 e2e/failure/responsive-a11y runs referenced here were run manually by the user on local emulators with synthetic data unless otherwise noted.

### Methodology
- **Evidence-first:** Real command outputs and observed results were recorded in `docs/TEST_PROGRESS.md`; this report summarizes those records.
- **Environment separation:** Mock mode (`ALLOW_LOCAL_MOCK=true`, FakeStore/mocks) vs real Firebase Emulators (Firestore/Auth/Storage) vs local frontend+emulators production-build e2e. Each result is labeled with its mode.
- **Defect handling:** Defects logged as BUG-xx with severity/status in `TEST_PROGRESS.md`; no source fixes applied as part of QA evidence collection (per AGENTS rules).
- **No fabrication rule:** Unrun items marked **Not Executed** / **not measured**. User-reported runs are explicitly labeled as user-reported and not agent-verified where applicable.
- **Test design techniques (from CSV/method):** API functional tests, boundary/EP, RBAC/IDOR/security negative tests, rules matrix, workflow integration, concurrency/idempotency checks, mocked provider failure handling, e2e UI observation, responsive viewport checks, and axe WCAG 2.1 A/AA scan.

## 3. Test Environment

| Item | Value (from evidence) |
|---|---|
| OS | Windows 11 (`10.0.26200-SP0`) |
| CPU | Intel64 Family 6 Model 142 Stepping 12, 8 logical CPUs |
| RAM | not measured (GetPhysicallyInstalledSystemMemory unavailable/0 via sandboxed ctypes) |
| Python | 3.14.4 |
| Node.js | v24.14.1 |
| Frontend stack (package.json) | Next.js 16.4.6, React 19.2.4, TypeScript ^5 |
| Frontend installed (observed) | `frontend/node_modules/next` 16.2.4 (stale local node_modules noted) |
| Backend stack | FastAPI + Firebase Admin (`backend/requirements.txt`, `backend/main.py`) |
| Firebase emulators (Stage 2) | Firestore `127.0.0.1:8087`, Storage `127.0.0.1:9199` (`firebase.test.json`, `firebase-tools@13.35.1` in scratch), PyCharm OpenJDK 25.0.4 |
| Firebase emulators (Stage 4 e2e) | Local emulators (Auth/Firestore used; seeded synthetic data). Exact ports used by e2e: Auth `127.0.0.1:9099`, Firestore `127.0.0.1:8087` (per e2e seed/tests). |
| Frontend e2e base URL | `http://127.0.0.1:3000` (Playwright config) |
| Backend local probe | `127.0.0.1:8014` (Stage 1b / BUG-12 probe context, manual run), `127.0.0.1:8017` (Stage 3 latency/load) |
| Browser automation | Playwright (`@playwright/test` in `e2e/package.json`), Chromium project |
| Data policy | Synthetic data only; Firebase emulators/mock mode only; no real Firebase project; no secrets printed |
| Network/external services | Real external services not used/verified (Gemini/Cohere/SMTP/Safepay/Jitsi live calls not measured) |

## 4. Test Strategy

| Layer | Strategy | Evidence |
|---|---|---|
| Static/quality gates | TypeScript typecheck, ESLint, frontend build attempts (Turbopack/webpack), commit-message check, dependency audits, lint/complexity scans | `npm run typecheck` passed; `npm run lint` passed with 22 warnings; build failed in sandbox (Turbopack root inference + webpack sandbox EPERM) — build issues recorded; `pip-audit` and `npm audit` executed; flake8/pylint/radon/vulture recorded |
| Backend API/logic (mock) | Pytest/unittest suites against FastAPI routes, middleware, auth, RBAC, validation, scheduling, payments, file handling, AI fallback logic using FakeStore/mocks | 191 collected; 178 pass/10 fail/3 skip (`pytest -q`); 88 Stage 2 tests; 11 Stage 3 tests |
| Rules/security (emulator) | Firestore/Storage rules matrix and workflow tests in real Firebase emulators; append-only/role/center constraints | 35 Node tests passed (5 rules-matrix + 14 rules + 14 workflows + 2 safety wrappers) |
| Concurrency/safety (emulator) | Panic delivery and regression emulator tests; idempotency/lock-contention checks | 3 Python emulator tests passed in isolation runs; panic retry/delivery evidence recorded |
| E2E/UI (local emulators) | Playwright role-login, dashboard timing, panic latency, ABC, medication, BUG-12 probe, failure scenarios, responsive+a11y sweep | Login 5/5 user-reported; timing 5/5 user-reported; panic 10/10 manual run (backend-stored deliveryLatencyMs min 2261/median 2841/max 3595 ms; all 10 deliveryStatus "delivered" in Firestore emulator; sender "Alert Recorded - Delivery Unconfirmed" was read right after sending and does not mean delivery failed); ABC 1/1 manual; medication 1/1 manual; BUG-12 probe executed manually (HTTP 200 cross-centre by direct authenticated API call only; the frontend calls this endpoint in `frontend/lib/firestore-api.ts` (lines 1402 and 1448) but the leak was not tested through the UI; evidence `docs/bug12-response.json`); failure scenarios executed manually (3/3 login observed, backend-down panic observed, Auth+Firestore emulator down observed); responsive-a11y 5/5 tests passed, 135 rows (manual run) |
| Accessibility/responsive | Playwright + axe WCAG 2.1 A/AA scan at 375/768/1440 for each role's sidebar pages; overflow check; screenshots/CSV | `docs/a11y_responsive.csv` (135 rows) |
| Performance | Backend endpoint latency, concurrent HTTP load, Firestore emulator query latency, frontend bundle/HTTP shell timing, Lighthouse mobile | Stage 3 measurements recorded; Lighthouse/latency/load values present |
| Traceability | Map README modules and SRS FRs to implementation status and real test IDs/files; identify gaps | `docs/traceability_matrix.md` |

## 5. Results by Stage (Real Counts)

### Stage 1 — Baseline Verification (2026-12-04/05 evidence window)

| Check | Result |
|---|---|
| Backend CI suite (`backend/tests`, `ALLOW_LOCAL_MOCK=true`) | **92 discovered: 89 Passed, 0 Failed, 3 Skipped** (6.129s) |
| Automated unit suite (`automated_unit_testing/backend_unit_tests`) | **69 Passed, 0 Failed** (0.078s) |
| Frontend TypeScript (`npm run typecheck`) | **Passed (exit 0)** |
| Frontend ESLint (`npm run lint`) | **Passed with 22 warnings, 0 errors** |
| Frontend build (default Turbopack) | **FAILED (exit 1)** — Turbopack root inference / access denied issue (BUG-02 context) |
| Frontend build (`npx next build --webpack`) | **Compiled & typechecked, FAILED at prerender (exit 1)** — sandbox `EPERM` during static page generation |
| Commit attribution check | **Passed (exit 0)** (6 commits checked) |
| QA emulator suite (`qa/`) | **NOT RUN (Blocked)** locally in Stage 1 (missing qa/node_modules, Java, Firebase CLI) |
| Manual QA workbooks (`special_care_360_testing/`) | **35 cases total: 13 Pass, 22 Not Executed** (inspection only) |

### Stage 1b — Boot/Config/Claims Audit

| Check | Result |
|---|---|
| Backend boot (`ALLOW_LOCAL_MOCK=true`) | **Started cleanly** in placeholder/mock mode |
| `GET /health` | **200** `{"status":"healthy"}` |
| `GET /` | **200** app status payload |
| Secrets/config scan | No service account/private keys in working tree history as real leaked prod secrets beyond documented local gitignored `.env` findings; local gitignored `backend/.env` contained API keys (masked in report). `gitleaks`/`trufflehog` not installed. |
| AI model/provider verification | `gemini-3.8-flash` valid (Google); `command-r-08-2024` valid (Cohere). Code/doc mismatches recorded (BUG-07, BUG-04). |
| SRS claims audit | HIPAA/AES/TLS/uptime/1000-users/2-3s claims marked unsupported/unmeasured as formal compliance/perf certification in evidence. |

### Stage 2 — API/Rules/Emulator Testing

| Suite | Mode | Result |
|---|---|---|
| Stage 2 Pytest (`backend/tests/test_pytest_*.py`, 4 files) | Mock (`ALLOW_LOCAL_MOCK=true`, FakeStore/mocks) | **88 collected: 84 Passed, 4 Failed** (14.31s / 10.71s recorded) |
| Full pytest (`python -m pytest -q`) | Mock | **191 collected: 178 passed, 10 failed, 3 skipped** (12.85s) |
| Existing unittest suite (untouched) | Mock | **92 discovered: 89 Passed, 0 Failed, 3 Skipped** (5.335s) |
| Firestore+Storage rules/workflows/safety (`qa/`) | Real Firebase Emulators | **35 Node tests: 35 Passed, 0 Failed** (43.48s) |
| Python emulator isolation reruns (`test_safety_emulator.py` + `test_regression_emulator.py`) | Real Firestore Emulator | **3/3 Passed** in fresh (8.616s), REST-cleared (6.278s), dirty (6.260s) runs |
| Coverage (all files, same 88-test run) | Mock | **59%** (4,354 stmts, 1,771 missed) |
| Coverage (runtime modules only) | Mock | **64%** (2,855 stmts, 1,021 missed) |
| Backend CSV total | Mixed (per row) | **137 rows: 127 Pass, 10 Fail, 0 Not Executed; 99 Mock, 38 Emulator** |

### Stage 3 — Security/Quality/Performance Audit

| Check | Result |
|---|---|
| Stage 3 security pytest | **11 collected: 5 Passed, 6 Failed** (5.42s / 4.16s recorded) |
| `pip-audit` | **3 known vulnerabilities in 2 packages** (`python-jose 3.5.0` PYSEC-2026-4298; `ecdsa 0.19.2` PYSEC-2026-1325) |
| `npm audit --omit=dev` | **5 High** |
| `npm audit` (all deps) | **17 total (1 Critical, 9 High, 7 Moderate)** |
| flake8 | **216 warnings/errors** |
| pylint | **9.18/10** |
| radon/vulture | Avg CC C (19.96), worst F=75 (`ai_insights.generate_iep_goals`); 1 vulture finding |
| Code quality score (evidence-based) | **6.5 / 10** (as recorded in TEST_PROGRESS) |
| Backend latency (25 sequential calls each) | p50/p95: `/health` 0.99/1.37ms; `/api/students?centerId=c1` 1.69/2.48ms; `/api/students/s1/medical` 1.70/2.39ms; `POST /api/daily-care` 1.79/2.52ms; `/api/abc/patterns/s1` 1.45/1.98ms; `/api/regression/alerts?centerId=c1` 1.83/2.48ms; `/api/payments/config` 1.49/2.35ms |
| Concurrent load (httpx + ThreadPoolExecutor, single-worker uvicorn, FakeStore) | **20 clients / 10.02s:** 6,233 requests, 622.3 RPS, 0 errors, p50 30.54ms, p95 36.29ms, p99 49.61ms, max 131.50ms. **50 clients / 10.09s:** 5,127 requests, 508.2 RPS, 0 errors, p50 74.87ms, p95 94.45ms, p99 130.92ms, max 190.67ms. |
| 1,000 concurrent users | **Not tested** |
| Firestore emulator query latency (synthetic 15-student dataset) | students by center p50 8.83/p95 11.51/max 106.33ms; journals by student p50 4.13/p95 5.00ms; ABC by student p50 4.11/p95 4.73ms; unresolved regression p50 7.95/p95 9.70ms; student+medical point get p50 7.98/p95 11.28ms |
| Panic delivery latency (emulator) | Direct `dispatch_alert`: 33-89ms (n=5). 4-thread concurrent emulator test: 2,062-4,289ms. Both under 5000ms in local emulator; production not measured. |
| Frontend bundle (Next build --webpack) | 55 static JS/CSS files, 2,425.8 KiB raw / 730.3 KiB gzipped; shared core chunk 471.5 KiB raw (142.3 KiB gzip) |
| Lighthouse (http://127.0.0.1:3015/, headless mobile) | Performance **83**, Accessibility **100**, Best Practices **100**, SEO **100**; FCP 1.8s, LCP **3.9s**, TBT 240ms, CLS 0, SI 1.8s, TTI 4.1s |

### Stage 4 — Playwright E2E / UI Evidence

| Test / artifact | Execution | Result |
|---|---|---|
| `e2e/tests/login.spec.ts` (all 5 roles) | User-reported (agent did not run) | First run: 4 passed, 1 failed (admin strict-mode duplicate heading). Second run: **5 passed (19.8s)** after selector `.first()` (user-reported) |
| `e2e/tests/dashboard-timing.spec.ts` | User-reported (agent did not run) | **5/5 tests passed** (user-reported); CSV present (`docs/dashboard_timing.csv`, 50 data rows) |
| `e2e/tests/bug12.spec.ts` | **Executed manually** (Local emulators, synthetic data) | Center-001 parent got HTTP 200 for center-002's alert (`alert-c2`); evidence `docs/bug12-response.json`. Confirmed by direct authenticated API call only; the frontend calls this endpoint in `frontend/lib/firestore-api.ts` (lines 1402 and 1448) but the leak was not tested through the UI. Severity Critical, status Open. |
| `e2e/tests/panic.spec.ts` | Manual run (recorded) | **10/10 runs passed**. click_to_receiver_visible_ms median 1253.5ms, p95 1993ms, max 1993ms (SRS 5000ms informational). Backend-stored Firestore `deliveryLatencyMs` for the 10 alerts: min 2261, median 2841, max 3595 ms; all 10 `deliveryStatus="delivered"` (checked in Firestore emulator). The sender heading showed "Alert Recorded - Delivery Unconfirmed" because the test read it right after sending, so it does not mean delivery failed. Earlier attempts did not reach measurement. |
| `e2e/tests/abc.spec.ts` | Manual run (recorded) | **1/1 passed (22.3s)** |
| `e2e/tests/medication.spec.ts` | Manual run (recorded) | **1/1 passed (21.5s)** |
| Daily Care journal e2e (`e2e/tests/journal.spec.ts`) | Manual run (recorded) | **Blocked/failing due to BUG-21** (journal form `#journal-notes` never appeared; missing-journal GET returned 403) |
| `e2e/tests/responsive-a11y.spec.ts` | **Executed manually** (Local emulators, synthetic data) | **5/5 tests passed, 135 rows** recorded in `docs/a11y_responsive.csv`. |
| `e2e/tests/failure-scenarios.spec.ts` | **Executed manually** (Local emulators, synthetic data) | Login 3/3 observed: wrong password shows "Incorrect email or password."; empty/invalid email blocked by native validation. Backend-down panic: alert recorded, heading "Alert Recorded - Delivery Unconfirmed" with guidance text. Auth+Firestore emulator down: login stayed on login page with no visible message (candidate Medium UX finding). |

### Stage 5 — Batch 1 regression after BUG-12 fix (manual, local emulators/synthetic data)

| Check | Before (tag `before-fixes`) | After (commit `8491adc`, `backend/routers/regression.py`) |
|---|---|---|
| `pytest -q` (full backend suite) | **178 passed, 10 failed, 3 skipped** | **183 passed, 5 failed, 3 skipped** |
| BUG-12 tests (5 cases) | Failed (BUG-12 reproduced) | **5 passed** (no new failures) |
| BUG-12 probe (`e2e/tests/bug12.spec.ts` / direct authenticated API call) | HTTP 200 returning centre-002 `alert-c2` (`docs/bug12-response.json`) | HTTP 403 `{"detail":"Centre mismatch"}` (`docs/bug12-response-after-fix.json`) |
| Remaining failures | 10 total (BUG-08, BUG-09, BUG-10, BUG-11, BUG-12 x5, BUG-13) | 5 total (BUG-08, BUG-09, BUG-10, BUG-11, BUG-13) |

Notes: Fix scope is `GET /api/regression/alerts` only. Not fixed: the demo/default-centre (`"center-001"`, `"demo-center-001"`) skip remains in `student_access.py` and in `save_observation` in `regression.py`. Caregiver role is now allowed (scoped) on this endpoint.

## 6. Bug Ledger (BUG-01 to BUG-21)

20 bugs are **Open** and **BUG-12 is Fixed (verified)** for the `GET /api/regression/alerts` endpoint (commit `8491adc`, `backend/routers/regression.py`; residual risk noted in BUG-12 row). Other severities/statuses are taken from `docs/TEST_PROGRESS.md`.

| Bug ID | Severity | Status | Module | Summary (evidence-based) |
|---|---|---|---|---|
| BUG&#8209;01 | High | Open | Authentication & User Provisioning | Caregiver accounts cannot be created anywhere in UI (no self-registration; admin/staff/parent flows do not create caregiver). |
| BUG&#8209;02 | Medium (repo defect; env issues noted separately) | Open | Frontend Build / Config | `next build` Turbopack can infer wrong workspace root when parent lockfile exists; `next.config.ts` missing `turbopack.root`/`outputFileTracingRoot`; local node_modules also stale (16.2.4 vs 16.4.6). |
| BUG&#8209;03 | Medium | Open | Documentation/Auth Rules/Manual QA | Contradictory auth rules: README/SRS/docs vs actual UI behavior; `@specialcare360.com` domain requirement not enforced in active code; manual test expectations outdated. |
| BUG&#8209;04 | Medium | Open | Backend AI Insights / Progress Videos | Deprecated `google-generativeai` SDK used; split AI provider configuration (Gemini/Cohere/VIDEO_GEMINI_API_KEY). |
| BUG&#8209;05 | Medium | Open | Automated Unit Tests (`automated_unit_testing`) | Auth/student-access tests do not exercise production logic faithfully (simulated store; patched `require_approved` bypassing centerId). |
| BUG&#8209;06 | Low | Open | QA Documentation / Frontend Quality | 22/35 manual workbook cases Not Executed; UAT plan incomplete; 22 ESLint warnings. |
| BUG&#8209;07 | Medium | Open | Backend AI Insights | Dead `GEMINI_API_KEY` gate in `/ai-insights/abc/{student_id}` (checks Gemini key but calls Cohere); `.env.example` misleading. |
| BUG&#8209;08 | Low (re-rated; API-contract only) | Open | Backend Auth Router | `POST /api/auth/register` rejects `caregiver` role (`400 Invalid role`) though rules/model support 5 roles. No current frontend caller. |
| BUG&#8209;09 | Low (re-rated; API-contract only) | Open | Backend Students Router | `GET /api/students` omits caregiver role (403) conflicting with `student_access`/rules. No current frontend caller. |
| BUG&#8209;10 | Medium | Open | Backend Therapy Sessions Router | `PUT /api/therapy-sessions/{session_id}` accepts `durationMinutes=0` because falsy check reuses old duration. |
| BUG&#8209;11 | Low | Open | Backend AI Insights | `POST /ai-insights/iep/{student_id}/next-goal` leaks raw exception detail in HTTP 500 on provider outage. |
| BUG&#8209;12 | **Critical** | Fixed (verified) | Backend Regression Alerts | Cross-centre/cross-family IDOR in `GET /api/regression/alerts` — **fixed for the alerts endpoint** (`backend/routers/regression.py`, commit `8491adc`). Before: probe returned HTTP 200 with centre-002 `alert-c2` (`docs/bug12-response.json`). After: probe returned HTTP 403 `{"detail":"Centre mismatch"}` (`docs/bug12-response-after-fix.json`); pytest 183 passed/5 failed/3 skipped (was 178/10/3) and the 5 BUG-12 tests pass, no new failures. Confirmed by direct authenticated API call only; frontend references endpoint as fallback (`frontend/lib/firestore-api.ts`) but leak was not reproduced through UI. **Residual risk (not fixed):** demo/default-centre (`"center-001"`, `"demo-center-001"`) skip remains in `student_access.py` and in `save_observation` in `regression.py`. Caregiver role is now allowed (scoped) on this endpoint. |
| BUG&#8209;13 | Medium | Open | Backend Students / Audit Trail | `GET/PUT /api/students/{student_id}/medical` write zero audit logs; frontend prefetch/audit dedupe nuances noted. |
| BUG&#8209;14 | High | Open | Dependencies (`backend` + `frontend`) | `pip-audit`: 3 known vulns in 2 packages (`python-jose`, `ecdsa`, no fix). `npm audit --omit=dev`: 5 High; full audit 17 total (1 Critical, 9 High, 7 Moderate). |
| BUG&#8209;15 | Medium | Open | Frontend Privacy/Storage | Regression alerts cached in unencrypted `localStorage` (`special_care_regression_alerts`), contradicting shared-device caution. |
| BUG&#8209;16 | Medium | Open | API/Auth/Frontend Config | Missing rate limiting, missing CSP and clinical API `Cache-Control: no-store` (except documents), weak password validation (8-char only / schema allows non-empty). |
| BUG&#8209;17 | Medium | Open | Backend Architecture / Frontend API wrappers | 31 dead backend REST endpoints, 6 unused `api.ts` exports, duplicated scheduling routers (`therapy_sessions.py` vs `therapy_timeline.py`). |
| BUG&#8209;18 | Low | Open | Code Quality | High cyclomatic complexity (`F=75`), raw error detail leak in `therapy_timeline.py:85`, untranslated Roman Urdu UI string in admin page. |
| BUG&#8209;19 | Medium | Open | Frontend Performance | Lighthouse mobile LCP 3.9s (TTI 4.1s) exceeds SRS 2-3s target (Performance score 83). |
| BUG&#8209;20 | Low | Open | Frontend Layout/Admin Dashboard | Duplicate "Admin Panel" `<h1>` rendered (TopBar + admin page); caused Playwright strict-mode ambiguity. |
| BUG&#8209;21 | **High** | Open | Daily Care / Firestore Rules / Frontend data access | Daily Care Journal cannot be opened for a day with no journal: missing `dailyCareJournals/{date}_{student}` read returned 403 for teacher while `students/s1` allowed; form never loads; create path not tested because form never loads. |

**Parent issue (recorded):** Caregiver role end-to-end gaps are consolidated across BUG-01 (UI), BUG-08 (backend auth API), BUG-09 (backend students API).

## 7. Integration Matrix

(Verbatim status summary from `docs/integration_matrix.md`; see that file for full notes.)

| Integration | Status | Evidence basis |
|---|---|---|
| Frontend <-> Firestore | **Connected** (emulator evidence; with known broken case) | Emulator e2e/panic/ABC/medication evidence; BUG-21 breaks missing-journal Daily Care read path. |
| Frontend <-> Auth | **Connected** (emulator evidence) | 5-role login/timing/e2e on local Auth emulator; real Firebase Auth not verified. Failure scenario (manual): with Auth+Firestore emulators down, login stayed on login page with no visible message (candidate Medium UX finding). |
| Frontend <-> Backend | **Connected (partial)** | Panic backend fan-out path involved; regression-alert endpoint called by the frontend and merged with Firestore results. BUG-12 fixed for the alerts endpoint (probe now 403, `docs/bug12-response-after-fix.json`; before-fix HTTP 200 leaked centre-002 `alert-c2`). Confirmed by direct authenticated API call only; frontend references endpoint as fallback (`frontend/lib/firestore-api.ts`) but leak was not reproduced through UI. Backend-down panic scenario executed manually: alert recorded, heading "Alert Recorded - Delivery Unconfirmed" with guidance text (sender heading was read right after sending; all 10 backend-stored panic alerts were `deliveryStatus="delivered"` in Firestore emulator). |
| Backend <-> Firestore | **Connected** (emulator/mock evidence) | Backend tests/emulator QA/panic delivery evidence; BUG-12 fixed for the alerts endpoint (probe now 403; before-fix HTTP 200 cross-centre leak for `alert-c2`, evidence `docs/bug12-response.json` / `docs/bug12-response-after-fix.json`). Residual risk: demo/default-centre skip remains in `student_access.py` and `save_observation`. |
| Storage | **Not verified** (runtime) / rules evidence only | Storage rules deny-all checks passed in QA; real storage flow not verified. |
| Gemini / Cohere | **Not verified** (real API) / mocked & source evidence only | Mocked tests only; no live AI calls. |
| SMTP | **Not verified** (real delivery) | No real SMTP send; panic email delivery not tested. |
| Safepay | **Not verified** | Mocked logic tests only; no real checkout/webhook. |
| Jitsi / JaaS | **Not verified** (real service) / partial code/mock evidence | Token logic mocked; no live meeting join. |
| Background jobs | **Connected (local code/emulator evidence, limited)** / **Not verified in production** | Retry sweeper/delivery evidence locally; placeholder mode disables loops; production not verified. |

## 8. Performance and Security Results Against SRS Targets

### 8.1 Performance vs SRS targets

| SRS/target claim (from evidence) | Measured result | Status vs target (evidence-limited) |
|---|---|---|
| Dashboard load 2-3s (NFR/SRS target, informational comparison only) | Dashboard timing (`docs/dashboard_timing.csv`, local emulators + production build, 5 roles, n=5 cold + n=5 warm each): Cold median/p95 (ms): admin 758/862, teacher 1239/1347, therapist 1255/1362, parent 1316/1390, caregiver 1349/1411. Warm reload median/p95 (ms): admin 380/439, teacher 590/707, therapist 564/718, parent 582/700, caregiver 551/703. All measured values < 2000ms. | **Below 2-3s in this local measurement** (informational only; not production/SRS certification). Not tested on real network, production Firebase, or large data sets. |
| Dashboard/page load 2-3s (Lighthouse mobile-throttled) | Lighthouse home (`http://127.0.0.1:3015/`): Performance 83, FCP 1.8s, **LCP 3.9s**, TBT 240ms, CLS 0, SI 1.8s, TTI 4.1s. | **Exceeds 2-3s target on LCP/TTI** under simulated mobile throttling (BUG-19, Open). |
| Panic alert within 5s | Panic e2e (local emulators, 10/10 runs): `click_to_receiver_visible_ms` median 1253.5ms, p95 1993ms, max 1993ms (all <= 5000ms). Sender confirmation also recorded (999-1929ms). Backend-stored Firestore `deliveryLatencyMs` for the 10 alerts: min 2261, median 2841, max 3595 ms; all 10 `deliveryStatus="delivered"` (checked in Firestore emulator). The sender heading showed "Alert Recorded - Delivery Unconfirmed" because the test read it right after sending, so it does not mean delivery failed. Emulator direct dispatch: 33-89ms (n=5); 4-thread concurrent emulator test: 2062-4289ms. | **Within 5s in local emulator measurements** (informational; not production). Email delivery/real network not tested. Production polling/WAN/SMTP delays not measured. |
| 1,000+ concurrent users | Not tested. Load test performed: 20 concurrent (10.02s) 6,233 req, 622.3 RPS, 0 errors, p95 36.29ms; 50 concurrent (10.09s) 5,127 req, 508.2 RPS, 0 errors, p95 94.45ms. Single-worker uvicorn + FakeStore; no AI/SMTP/Safepay/FFmpeg/real Firestore contention. | **Not measured / not met by evidence** (only 20/50 concurrent tested). |
| 99.9% uptime | No uptime monitoring/run evidence. | **Not measured**. |
| Backend endpoint latency | p50 0.99-1.83ms, p95 1.37-2.52ms across sampled endpoints (25 calls each). | Measured (local mock/FakeStore); not an SRS target metric. |

### 8.2 Security results vs SRS/security expectations

| Security expectation / control | Evidence result | Status |
|---|---|---|
| HIPAA compliance (formal) | TEST_PROGRESS states "Unsupported as formal compliance"; controls exist but do not establish HIPAA/FERPA compliance. | **Not certified / not measured as compliance**. |
| AES-256 at rest / TLS 1.2+ in transit | Relies on Google/Firebase/GCP and host defaults; no app-level encryption; production hosting unprovisioned. | **Not measured/verified by app evidence** (platform-reliant). |
| RBAC / center isolation | Rules matrix and backend tests exercised RBAC; but BUG-12 shows cross-centre regression alert IDOR (Critical, Open). BUG-08/BUG-09 are caregiver API-contract gaps. | **Partially evidenced; broken case exists (BUG-12 Open)**. |
| Audit trail | Append-only `auditLogs` rules/workflows evidenced (EMU-QA-04/19/33 etc.); but BUG-13: medical GET/PUT write zero backend audit logs. | **Partially evidenced; gap exists (BUG-13 Open)**. |
| Signed URL expiry (documents) | `file_storage.py` enforces 5-minute signed URL lifetime (code evidence). | **Evidenced in code/test context**; real storage not verified. |
| Input validation / injection / XSS | No `dangerouslySetInnerHTML`/`innerHTML`/`eval` found in frontend scan; email HTML escaping tested; SQL/NoSQL injection-style strings tested in Stage 3; XSS payload handling noted in tests. | **Partially evidenced**. |
| Security headers / CSP / cache control / rate limiting | No CSP in `next.config.ts`; no FastAPI security headers/rate limiting; `Cache-Control: no-store` only on documents endpoint (per BUG-16). CORS allowlist verified for untrusted origin. | **Gaps Open (BUG-16)**. |
| Password policy | Weak 8-char checks / schema allows non-empty (BUG-16). | **Gap Open (BUG-16)**. |
| Dependency vulnerabilities | `pip-audit`: 3 vulns/2 packages (`python-jose`, `ecdsa`, no fix). `npm audit --omit=dev`: 5 High; full 17 total. | **Open (BUG-14)**. |
| Shared-device data exposure | Regression alerts cached in unencrypted localStorage (BUG-15). PWA/service worker excludes Firestore/API/signed URLs/pages. | **Gap Open (BUG-15)**. |

## 9. Accessibility and Responsive Findings

**Source:** `docs/a11y_responsive.csv` (135 data rows; header + 135 rows). Sweep design (per TEST_PROGRESS/spec): Playwright + axe WCAG 2.1 A/AA tags (`wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa`), viewports 375/768/1440, sidebar pages visited by clicking links per role. Findings recorded as observations (test designed not to fail on findings).

### 9.1 Coverage

| Role | Pages checked (rows / 3 widths) | Rows |
|---|---:|---:|
| admin | 11 pages | 33 |
| teacher | 10 pages | 30 |
| therapist | 9 pages | 27 |
| parent | 10 pages | 30 |
| caregiver | 5 pages | 15 |
| **Total** |  | **135** |

### 9.2 Overflow findings (horizontal overflow = true)

- Rows with `overflow=true`: **22 / 135**. Rows with `overflow=false`: **113 / 135**.
- Overflow observed (by role/page/width):
  - Admin: Students (375, 768), Documents & Reports (375), Admin Panel (375)
  - Teacher: Students (375, 768), IEP Builder (375), Documents & Reports (375), Panic Alert (375)
  - Therapist: Students (375, 768), IEP Builder (375), Documents & Reports (375), Panic Alert (375)
  - Parent: Students (375, 768), IEP Builder (375), Documents & Reports (375), Fees & Billing (375)
  - Caregiver: Students (375, 768), Documents & Reports (375)
- Pattern: overflow is concentrated at **375px** (and Students also at 768px for all roles with Students page). No overflow recorded at 1440px.

### 9.3 Axe findings (WCAG 2.1 A/AA)

- Rows with `axe_violation_count > 0`: **42 / 135**. Rows with `axe_violation_count = 0`: **93 / 135**.
- Violations recorded (rule | impact | nodes, aggregated by occurrence in CSV rows):
  - `select-name` | critical | 1 node — 12 occurrences (IEP Builder across roles/widths where present)
  - `label` | critical | 1 node — 12 occurrences (Daily Care across roles/widths where present)
  - `color-contrast` | serious | 2 nodes — 12 occurrences (Dynamic Therapy Timeline across roles/widths where present)
  - `select-name` | critical | 3 nodes — 6 occurrences (Dynamic Therapy Timeline for some roles)
  - `color-contrast` | serious | 1 node — 6 occurrences (Admin Panel; Panic Alert on specific role/width rows)
  - `select-name` | critical | 4 nodes — 3 occurrences (Dynamic Therapy Timeline admin)
  - `select-name` | critical | 2 nodes — 3 occurrences (Dynamic Therapy Timeline parent)

**Pages with recorded axe violations:** IEP Builder (`select-name`), Daily Care (`label`), Dynamic Therapy Timeline (`color-contrast`, `select-name`), Admin Panel (`color-contrast`), Panic Alert (`color-contrast` on recorded rows).  
**Pages with no axe violations recorded in CSV:** Students, ABC Tracker, Teletherapy, Home Plan, Messages, Documents & Reports, Alerts, Fees & Billing (all recorded rows show 0).

### 9.4 Accessibility/responsive limitations

- This is an automated axe + overflow sweep, not a full manual accessibility audit (no screen-reader, keyboard-only, focus-order, cognitive, or real-device testing recorded).
- Results are from the recorded local environment/CSV; agent did not independently re-run the sweep in this turn.
- "No violations" in axe does not prove accessibility conformance.

## 10. Limitations (What Was NOT Tested)

- **Baseline / re-test scope:** All test results and bug statuses refer to the repository state at commit `dd5c936` (tag `before-fixes` plus the BUG-12 fix `8491adc`). Later upstream commits (e.g. `7bfccf1` "Scope regression alerts to the caller's centre or family", account creation API, audit of record views, rate limiting, security headers, WCAG fixes) are claimed to address some listed findings; they were NOT re-tested in this report. BUG-12 was also fixed independently upstream.
- **Real Firebase/production:** No real Firebase project used. No production Firestore/Auth/Storage/Safepay/SMTP/Gemini/Cohere/Jitsi configuration validated.
- **External integrations (live):** Gemini/Cohere live API calls not run (mocked only). SMTP real delivery not tested. Safepay live checkout/webhook not tested. Jitsi/JaaS live meeting join/token validation not tested.
- **Load/performance:** 1,000 concurrent users not tested. Load test limited to 20 and 50 concurrent clients (10.02s/10.09s) on single-worker uvicorn + FakeStore; no AI/SMTP/Safepay/FFmpeg/real Firestore contention. Production uptime not measured.
- **Performance realism:** Dashboard timing and panic latency measured on local emulators + production build/synthetic data (1 student context) only; not tested on real network, production Firebase, or large datasets. Lighthouse was mobile-throttled home-page probe; authenticated full-flow Lighthouse not measured.
- **E2E gaps:** Daily Care journal e2e blocked by BUG-21 (create path not tested because form never loads). Panic earlier attempts did not reach measurement (recorded). Agent did not independently verify user-reported Playwright passes. BUG-12 probe, failure scenarios, and responsive-a11y were run manually by the user (Local emulators, synthetic data) and are reflected in this report; they were not re-run by the agent. Auth+Firestore-down failure scenario surfaced a candidate Medium UX finding (login stayed on login page with no visible message) — not logged as a BUG-xx in `TEST_PROGRESS.md` evidence reviewed.
- **UI/manual coverage:** Manual workbook shows 35 cases total: 13 Pass, 22 Not Executed. No full manual UAT signoff. No real-device/mobile-browser testing beyond viewport emulation evidence; PWA install/real mobile behavior not measured.
- **Accessibility:** Automated axe + overflow sweep only (executed manually: 5/5 tests passed, 135 rows, local emulators/synthetic data); no screen-reader, keyboard-only traversal, focus-order audit, cognitive/readability review, or manual WCAG conformance audit.
- **Security/compliance:** No formal HIPAA/FERPA compliance assessment. No penetration test against deployed environment. No production TLS/cert/config verification. `gitleaks`/`trufflehog` not installed for secret scan.
- **Build/CI environment gaps:** Turbopack default build failed in sandbox due environment/root-inference issue; webpack prerender failed with sandbox EPERM. QA emulator suite was blocked locally in Stage 1 (tools missing) though executed in Stage 2 environment.
- **Data/scale:** Synthetic data only (small dataset, e.g., 1 linked student in e2e seed context; 15-student synthetic emulator query dataset). No migration/backup/restore testing.
- **Known unresolved defects:** BUG-01 to BUG-21 except BUG-12 remain Open (no fix evidence in source files for those 20). BUG-12 is Fixed (verified) for the `GET /api/regression/alerts` endpoint; residual demo/default-centre skip remains in `student_access.py` and `save_observation`. Auth+Firestore-down failure scenario surfaced a candidate Medium UX finding (login stayed on login page with no visible message) — not logged as a BUG-xx in `TEST_PROGRESS.md`.

## 11. Recommendations

| Priority | Recommendation | Related evidence/bug |
|---|---|---|
| P0 | BUG-12 fixed for the alerts endpoint (verified); remove the demo/default-centre skip in `student_access.py` and `save_observation` (`regression.py`), and add a non-default-centre regression test. | BUG-12 (Fixed for alerts endpoint; residual risk) |
| P0 | Fix Daily Care missing-journal read path (rules/API/UI contract) so teacher can open/create first journal for a day; add emulator/e2e regression. | BUG-21 (High, Open) |
| P1 | Resolve caregiver end-to-end provisioning/access consistency (UI provisioning + backend role handling + docs/rules alignment). | BUG-01/BUG-08/BUG-09 |
| P1 | Address dependency vulnerabilities (`python-jose`/`ecdsa` replacement path; Firebase/grpc/transitive npm updates) and re-run audits. | BUG-14 |
| P1 | Add backend security controls: rate limiting, CSP/security headers, clinical `Cache-Control: no-store`, stronger password policy. | BUG-16 |
| P1 | Remove/guard localStorage caching of clinical regression alerts on shared devices; align with PWA privacy behavior. | BUG-15 |
| P1 | Add/repair backend audit logging for medical profile read/write and verify audit completeness. | BUG-13 |
| P2 | Fix therapy session duration validation (`0`), AI next-goal error leakage, ABC AI key/provider mismatch, and deprecated AI SDK split. | BUG-10/BUG-11/BUG-07/BUG-04 |
| P2 | Reduce dead endpoints/duplicate routers/unused wrappers; align docs and auth policy (`@specialcare360.com`/self-registration). | BUG-17/BUG-03 |
| P2 | Improve performance/accessibility: investigate LCP 3.9s, fix axe critical issues (`select-name`, `label`) and overflow at 375/768px. | BUG-19, a11y CSV |
| P2 | Stabilize frontend build config (`turbopack.root`/`outputFileTracingRoot`) and clean local node_modules drift. | BUG-02 |
| P3 | Re-run/record remaining manual UAT workbook cases (22/35 Not Executed) and close evidence gaps with post-fix regression runs; log the Auth+Firestore-down no-message UX observation as a tracked bug if confirmed. | Stage 4/manual QA gaps |
| P3 | Re-run all tests after fixes and update `TEST_PROGRESS.md`/CSV with real post-fix evidence. | All |

## 12. Rubric-Aligned Self-Assessment (Evidence-Based, No Unsupported Grade)

No rubric score/grade is assigned because no official rubric scoring sheet with weights/thresholds was provided in the evidence files. The table below maps evidence to common FYP testing/V&V criteria.

| Rubric criterion (common) | Evidence present | Gaps / risk | Grade/score |
|---|---|---|---|
| Test planning & traceability | Traceability matrix maps README modules and SRS FRs to status/tests/gaps; test strategy and scope documented. | Some mappings marked Unverified/NO TEST where evidence absent. | **Not graded (no rubric provided)** |
| Test execution & coverage | 191 backend tests collected (178 pass/10 fail/3 skip); 137 CSV cases (127 Pass/10 Fail/0 Not Executed, 99 Mock/38 Emulator); 35 emulator QA passed; E2E login/timing/panic/ABC/medication/BUG-12 probe/failure-scenarios/responsive-a11y executed (manual/user-reported, local emulators, synthetic data). | 22/35 manual QA workbook cases Not Executed; Daily Care journal e2e blocked by BUG-21; several real integrations not tested. | **Not graded (no rubric provided)** |
| Defect reporting quality | 21 defects logged (BUG-01-BUG-21) with severity/status/evidence/steps in TEST_PROGRESS; Open unless fixed. | No closure verification/fix regression runs. | **Not graded (no rubric provided)** |
| Security testing | RBAC/rules matrix, IDOR tests, webhook validation, audit checks, dependency audits, XSS/storage inspection performed. | Critical IDOR (BUG-12) open; audit gap (BUG-13); missing controls (BUG-16); vulnerable deps (BUG-14); no prod pen test. | **Not graded (no rubric provided)** |
| Performance/non-functional | Dashboard timing, panic latency, backend latency/load, Firestore query latency, Lighthouse/bundle measurements recorded. | 1,000-user load not tested; LCP exceeds 2-3s in Lighthouse; no production/network/uptime evidence. | **Not graded (no rubric provided)** |
| Accessibility/responsiveness | 135-row axe WCAG 2.1 A/AA + overflow sweep across 5 roles and 3 widths. | Automated only; violations/overflow present; no manual a11y audit. | **Not graded (no rubric provided)** |
| Professionalism/evidence integrity | Results labeled by mode; not-run items marked Not Executed/not measured; user-reported/manual runs identified with environment (local emulators, synthetic data). | Agent did not independently re-run user-reported/manual Playwright executions; evidence relies on recorded artifacts/user reports. | **Not graded (no rubric provided)** |

**Self-assessment conclusion (evidence-based):** The project has substantial automated and emulator-based QA evidence for core backend/rules/safety flows, plus initial E2E/performance/a11y artifacts. One fix was applied and verified (BUG-12 for `GET /api/regression/alerts`, commit `8491adc`; pytest 183 passed/5 failed/3 skipped, probe now 403). However, release confidence is limited by remaining open defects (including BUG-21, High), unverified real integrations, missing 1,000-user/production evidence, and incomplete manual/UAT execution. No numeric grade is claimed.

### 12.1 Mapping to the panel rubric (evidence only, no marks assigned)
| Panel criterion (weight) | Evidence in this report | Gaps |
|---|---|---|
| Work completed (15) | 191 backend tests collected (178 pass/10 fail/3 skip; after BUG-12 fix 183 pass/5 fail/3 skip), 35 emulator rules/workflow tests passed, 9 Playwright specs (login, dashboard timing, panic, ABC, medication, daily care, BUG-12 probe, failure scenarios, responsive/axe), 21 defects logged | 22 of 35 manual workbook cases not executed; no e2e for IEP Builder, fees, documents, messaging, teletherapy, home plan; one fix applied (BUG-12), verified |
| Report and documentation quality incl. design artifacts (20) | This report, traceability matrix, integration matrix, TEST_PROGRESS.md log, CSV evidence files, Mermaid sources for ERD, use case and component diagrams | Diagram images are not rendered (sources only); parts of the traceability matrix predate Stage 4; SRS/README/auth documentation mismatch recorded as BUG-03 |
| Code quality (20) | pylint 9.18/10, flake8 216 findings, ESLint 22 warnings, tsc passes, radon worst complexity F (75), evidence-based score 6.5/10 | Very large files, 31 dead endpoints and duplicated routers (BUG-17), deprecated AI SDK (BUG-04), high complexity hotspots |
| Code integration (20) | Integration matrix: frontend with Firestore, Auth and backend connected on local emulators; backend with Firestore connected on emulators/mock | BUG-12 fixed (alerts endpoint, verified; residual demo-centre skip); BUG-21 (High) open; caregiver role gaps (BUG-01, 08, 09); real Storage, Gemini/Cohere, SMTP, Safepay, Jitsi not verified |
| Final product quality: error handling, UI, validation, bugs (25) | Observed error handling (wrong password message, backend-down panic guidance text), medication "not given" requires a note, 135-row responsive/axe sweep, panic and dashboard timings against SRS targets | 22 overflow combinations flagged (3 checked visually), axe critical issues (select-name, label), silent login failure when services are unreachable (candidate), 20 open bugs (BUG-12 fixed/verified for alerts endpoint) |

## Appendix A: Design Artifacts
Diagrams were derived from the real code and rules (see the Source line in each .mmd file); items that could not be verified are marked "unverified" there.

### A.1 Firestore ERD
Diagram source (Mermaid, image not rendered): `docs/design/erd_firestore.mmd`

### A.2 Use Case Diagram
Diagram source (Mermaid, image not rendered): `docs/design/use_case.mmd`

### A.3 Component Diagram
Diagram source (Mermaid, image not rendered): `docs/design/component_diagram.mmd`

## Appendix B: Traceability Matrix

Note (added after Stage 4): this matrix was drafted before the Playwright e2e runs, so some "NO TEST" entries and the statement in section C are outdated. Playwright e2e specs now exist for: login of all 5 roles (login.spec.ts), dashboard timing (dashboard-timing.spec.ts), Panic alert (panic.spec.ts), ABC Tracker (abc.spec.ts), Medication (medication.spec.ts), Daily Care journal (journal.spec.ts, blocked by BUG-21), the BUG-12 probe (bug12.spec.ts), failure scenarios (failure-scenarios.spec.ts) and a responsive/axe sweep of every role's sidebar pages at 375/768/1440 px (responsive-a11y.spec.ts). Functional UI flows with no e2e test: IEP Builder, Fees & Billing, Documents & Reports, Care-Team Messaging, Teletherapy, Home Plan, Audit Log, and PWA installability/offline behaviour. Two status entries below should be read with open defects: module 3 (Daily Care Journal) and FR-3.2.4.1/3.2.4.2 are affected by BUG-21 (High), and module 10 (Progress Tracking) and FR-3.2.2.2 are affected by BUG-12 (Critical).

# Traceability Matrix — Special Care 360 (Stage 6 documentation prep)

Source: `README.md` (Modules 1-15), `docs/Special_Care_360_SRS_Completed.docx` (FR-3.2.1.1–FR-3.2.5.3 extracted text), `docs/SRS.md`, `docs/SRS_IMPLEMENTATION_STATUS.md`, `docs/TEST_PROGRESS.md` (Stage 1b/Stage 2 findings, read-only), `docs/test_cases_backend.csv`, `backend/tests/` (test file names), `firestore.rules`, `frontend/lib/*`, `backend/routers/*`, `backend/main.py`.

Notes:
- "Implementation status" uses Stage 1b/Stage 2 findings from `docs/TEST_PROGRESS.md` where available (read-only). Where Stage 1b did not rate a README module directly, status is marked `Unverified` with the closest evidence.
- "Real test IDs" are only IDs/names present in `docs/test_cases_backend.csv` or actual backend test files. No test IDs were invented.
- "NO TEST" = no automated backend CSV test case and no backend test file mapped for that requirement/module. Manual cases are mentioned only when named in source docs (not CSV IDs).

## A. README Modules (15) → Status / Tests / Rubric

| README Module | Implementation status (from Stage 1b / source) | Real test IDs (CSV) / test files | Rubric criteria supported (inferred from SRS/README scope) | Test gap |
|---|---|---|---|---|
| 1. Auth (role-based login, password reset, admin approval) | Partial (BUG-01 caregiver not creatable in UI; BUG-03 `@specialcare360.com`/self-registration mismatch; BUG-08/BUG-09 backend caregiver API-contract gaps, low/no UI impact). Source: `docs/TEST_PROGRESS.md` Stage 1/1b/2/3. | PY-002..PY-015 (Auth Middleware/Auth Router), PY-016 (Student Access), EMU-QA-06..QA-11, QA-16 (rules/workflows). Files: `backend/tests/test_api_security.py`, `test_pytest_auth_and_access.py`, `test_identity_initialization.py`, `test_caregiver_access.py`, `qa/rules.test.cjs`, `qa/rules-matrix.test.cjs`. | Security/RBAC, authentication, access control, auditability. | **NO TEST** for password-reset email flow, neutral login message UI, `@specialcare360.com` domain enforcement (no such enforcement in code per BUG-03), caregiver UI provisioning (BUG-01). |
| 2. Student Profiles (searchable list, Overview/Medical/Care Plan/Emergency) | Partial (core implemented; caregiver list access mismatch in backend API BUG-09; frontend uses Firestore directly). Source: `README.md`, `docs/SRS.md` FR-2.x, `docs/TEST_PROGRESS.md` Stage 1b/2. | PY-016..PY-024 (Student Access/Students Router/CarePlan & Medical), PY-095 (concurrency), EMU-QA-07, QA-12, QA-21, QA-22. Files: `test_pytest_auth_and_access.py`, `test_caregiver_access.py`, `test_iep_access.py`, `test_pytest_stage3_security_and_retry.py`, `qa/rules.test.cjs`, `qa/workflows.test.cjs`. | Data model, RBAC, CRUD integrity, concurrency control. | **NO TEST** for student profile UI tabs/search, emergency tab rendering, archive-vs-delete UI behavior (only rules/workflow partial coverage). |
| 3. Daily Care Journal (teacher journaling + parent read-only Daily Digest) | Implemented (Stage 1b: Daily Care Journal implemented). Source: `docs/TEST_PROGRESS.md` Stage 1b, `docs/SRS.md` FR-3.1/3.2. | PY-025..PY-028. Files: `backend/tests/test_pytest_clinical_and_ai.py`, `test_api_security.py` (daily care related coverage present in suite), `qa/workflows.test.cjs`. | Functional correctness, role-based access, input validation, notifications. | **NO TEST** for parent read-only Daily Digest UI and notification bell content/end-to-end delivery. |
| 4. Medication Safety (dose admin records, missed-dose alerts) | Partial (monitor disabled in mock/placeholder mode; requires real service account + running backend). Source: `docs/TEST_PROGRESS.md` Stage 1b, `README.md` notes. | PY-051..PY-054, PY-096..PY-099, EMU-PY-02. Files: `test_medication_monitor.py`, `test_pytest_safety_and_reminders.py`, `test_pytest_stage3_security_and_retry.py`, `test_safety_emulator.py` (via EMU-QA-34). | Safety-critical logic, scheduling/timezone correctness, idempotency, alerts. | **NO TEST** for frontend medication schedule/admin UI, real-time parent/admin notification UI. |
| 5. ABC Behavioural Tracker (incidents, heatmap, trends, AI pattern insights) | Partial (AI endpoint gated by dead `GEMINI_API_KEY` check in ABC path per BUG-07; core tracking implemented). Source: `docs/TEST_PROGRESS.md` Stage 1b/BUG-07. | PY-029..PY-031. Files: `test_pytest_clinical_and_ai.py`, `qa/workflows.test.cjs` (ABC timestamp preservation EMU-QA-23), `qa/rules-matrix.test.cjs`. | Clinical data capture, analytics, AI integration, validation. | **NO TEST** for ABC incident create/list UI filters (date range/time-of-day/location/sensory), heatmap/trend chart rendering, parent notification on incident. |
| 6. Panic Alert System (real-time alerts, fan-out, email) | Implemented (core; delivery retry exists in live/emulator mode; SMTP optional). Source: `docs/TEST_PROGRESS.md` Stage 1b/3, `backend/panic_delivery.py`. | PY-055..PY-056, PY-089..PY-090, EMU-PY-01, EMU-QA-31, EMU-QA-34. Files: `test_safety_delivery.py`, `test_safety_emulator.py`, `test_pytest_safety_and_reminders.py`, `test_pytest_stage3_security_and_retry.py`, `qa/safety-emulator.test.cjs`, `qa/workflows.test.cjs`. | Safety-critical alerting, real-time behavior, reliability/idempotency, email fallback. | **NO TEST** for end-to-end Firestore onSnapshot admin alert UI, real SMTP delivery, 5-second latency in live environment (noted unmeasured in TEST_PROGRESS). |
| 7. Fees & Billing (admin invoicing/payment recording, parent billing view) | Partial (Safepay unconfigured locally; bank transfer/manual flows implemented). Source: `docs/TEST_PROGRESS.md` Stage 1b, `docs/SRS.md` FR-9.x. | PY-067..PY-078. Files: `test_payments.py`, `test_pytest_payments_teletherapy_files.py`. | Financial workflow integrity, security (webhook signature/amount checks), role access. | **NO TEST** for admin invoice UI, parent billing UI, bank-transfer submission UI rules, receipt/CSV export. |
| 8. Teletherapy (scheduled remote sessions, embedded Jitsi, session summaries) | Implemented (Jitsi/JaaS + Meet backup; provider/token logic present). Source: `docs/TEST_PROGRESS.md` Stage 1b, `backend/routers/teletherapy.py`. | PY-079 (Teletherapy JaaS token minting). Files: `test_teletherapy_provider.py`, `test_pytest_payments_teletherapy_files.py`. | Scheduling, secure access control, third-party integration. | **NO TEST** for teletherapy scheduling UI, embedded Jitsi room join flow, session summary persistence/display, Google Meet backup UI. |
| 9. Home Plan Bridge (assigned activities, guardian logging, adherence, discussion threads, progress videos) | Implemented (Stage 1b). Source: `docs/TEST_PROGRESS.md` Stage 1b, `frontend/lib/teletherapy-api.ts`, `backend/routers/progress_videos.py`. | PY-083..PY-088 (progress video/document-adjacent file limits/AI/transcript paths in CSV module naming), EMU-QA-08/QA-13/QA-30 (home plan/messages scope/workflow). Files: `test_pytest_payments_teletherapy_files.py`, `qa/rules.test.cjs`, `qa/workflows.test.cjs`. | Care continuity, parent engagement, secure media handling, access control. | **NO TEST** for home-plan activity CRUD UI, adherence calculation, discussion thread UI, video upload/playback UI end-to-end. |
| 10. Progress Tracking (mastery %, per-goal charts, early regression alerts) | Implemented (Stage 1b). Source: `docs/TEST_PROGRESS.md` Stage 1b, `docs/SRS.md` FR-5.3-5.5. | PY-032..PY-044, PY-100, EMU-PY-03, EMU-QA-01/QA-06/QA-20/QA-27/QA-28/QA-29. Files: `test_regression.py`, `test_regression_emulator.py`, `test_pytest_clinical_and_ai.py`, `test_pytest_stage3_security_and_retry.py`, `qa/rules.test.cjs`, `qa/workflows.test.cjs`. | Clinical progress measurement, regression detection, data integrity/concurrency. | **NO TEST** for per-goal progress chart UI, mastery-line visualization, parent/staff dashboard presentation. |
| 11. Care-Team Messaging (one live thread per child) | Implemented (Stage 1b). Source: `docs/TEST_PROGRESS.md` Stage 1b, `frontend/lib/messaging-api.ts`, `firestore.rules`. | EMU-QA-02/QA-03/QA-18/QA-30 (rules/workflows for careMessages). Files: `qa/rules-matrix.test.cjs`, `qa/rules.test.cjs`, `qa/workflows.test.cjs`. | Communication, RBAC, append-only integrity, realtime updates. | **NO TEST** (backend CSV) for messaging API/unit behavior; no `backend/tests/*messag*` file. **NO TEST** for message notification fan-out UI/e2e. |
| 12. Documents & Reports (private sharing, printable progress reports) | Partial (documents require configured private storage/service account; uploads return 503 without setup). Source: `docs/TEST_PROGRESS.md` Stage 1b. | PY-079..PY-088 (Student Documents cases in CSV), EMU-QA-05/QA-19. Files: `test_documents.py`, `test_file_storage.py`, `test_pytest_payments_teletherapy_files.py`, `qa/rules-matrix.test.cjs`. | Secure file handling, privacy, RBAC, auditability. | **NO TEST** for printable progress report generation (frontend), signed-link download UX, storage lifecycle in real Firebase Storage. |
| 13. Appointment Reminders (24h/1h in-app reminders) | Partial (disabled in mock mode; requires real service account + continuously running backend). Source: `docs/TEST_PROGRESS.md` Stage 1b, `README.md`. | PY-057..PY-066. Files: `test_appointment_reminders.py`, `test_pytest_safety_and_reminders.py`. | Scheduling reliability, idempotency, notification correctness. | **NO TEST** for real Firestore reminder marker integration in emulator/production, UI surfacing of reminder notifications. |
| 14. Audit Log (append-only, admin-only, CSV export) | Implemented (Stage 1b). Source: `docs/TEST_PROGRESS.md` Stage 1b, `frontend/lib/audit.ts`, `backend/audit.py`. | PY-067 (audit truncation/failure tolerance in CSV; see CSV row), EMU-QA-04/QA-19/QA-33. Files: `test_pytest_safety_and_reminders.py`, `qa/rules-matrix.test.cjs`, `qa/rules.test.cjs`, `qa/workflows.test.cjs`. | Accountability, compliance support, tamper resistance. | **NO TEST** for admin audit log UI filters/export button end-to-end, backend audit API coverage beyond unit tolerance. |
| 15. Mobile (PWA) (installable, phone-friendly layout) | Implemented as PWA (Stage 1b / SRS FR-11.1-11.2). Source: `docs/TEST_PROGRESS.md` Stage 1b, `docs/SRS.md`, `README.md`. | No CSV/backend test IDs. Manual reference in SRS status: `TC-P05` (named in `docs/SRS.md` NFR-7 / SRS implementation status context). | Usability, accessibility/responsiveness, deployment readiness. | **NO TEST** (automated). No Playwright/mobile viewport automation; no backend CSV coverage. |

## B. SRS FRs (SRS_Completed.docx: FR-3.2.1.1 – FR-3.2.5.3) → Status / Tests / Rubric

| SRS FR (SRS_Completed.docx) | Requirement (source text) | Implementation status (Stage 1b / evidence) | Real test IDs (CSV) / test files | Rubric criteria supported | Test gap |
|---|---|---|---|---|---|
| FR-3.2.1.1 | Provide digital interface for ABC incident logging | Implemented (ABC tracker present; Stage 1b: core implemented). Source: `docs/TEST_PROGRESS.md` Stage 1b, `frontend/app/dashboard/abc-tracker/page.tsx`, `frontend/lib/firestore-api.ts`. | PY-029. Files: `test_pytest_clinical_and_ai.py`, `qa/workflows.test.cjs` (EMU-QA-23 timestamp preservation), `qa/rules-matrix.test.cjs`. | Functional correctness, data capture. | **NO TEST** for UI form submission/validation and role-based UI behavior. |
| FR-3.2.1.2 | Analyze observations to identify triggers | Partial (BUG-07: ABC AI endpoint checks `GEMINI_API_KEY` then calls Cohere; dead gate/misconfig can return 503). Source: `docs/TEST_PROGRESS.md` Stage 1b/BUG-07. | PY-030, PY-031. Files: `test_pytest_clinical_and_ai.py`, `backend/tests/test_pytest_clinical_and_ai.py`. | AI integration, correctness, error handling. | **NO TEST** for fixed-provider contract after BUG-07 resolution; no end-to-end AI output quality evaluation. |
| FR-3.2.1.3 | Generate behavioral pattern reports | Implemented (patterns/heatmap endpoints and client compute). Source: `backend/routers/abc_tracker.py`, `frontend/lib/firestore-api.ts`. | PY-029. Files: `test_pytest_clinical_and_ai.py`. | Analytics/reporting, correctness. | **NO TEST** for report/export UI, filter interactions (location/sensory/time-of-day) beyond unit computations. |
| FR-3.2.2.1 | Monitor mastery levels across IEP goals | Implemented. Source: `docs/TEST_PROGRESS.md` Stage 1b, `backend/routers/regression.py`. | PY-032..PY-044, EMU-PY-03. Files: `test_regression.py`, `test_regression_emulator.py`, `test_pytest_clinical_and_ai.py`. | Clinical logic, boundary validation. | **NO TEST** for UI-level mastery monitoring dashboard across roles. |
| FR-3.2.2.2 | Generate immediate clinical alerts on regression | Implemented. Source: `backend/routers/regression.py`, `frontend/lib/firestore-api.ts`, `docs/TEST_PROGRESS.md`. | PY-034..PY-044, EMU-PY-03, EMU-QA-20. Files: `test_regression.py`, `test_regression_emulator.py`, `test_pytest_clinical_and_ai.py`, `qa/workflows.test.cjs`. | Safety/clinical alerting, reliability. | **NO TEST** for real-time therapist/admin alert UI acknowledgement workflow e2e. |
| FR-3.2.2.3 | Provide Panic Button for emergency assistance | Implemented (client write + backend fan-out; delivery pending retry semantics). Source: `backend/routers/panic.py`, `frontend/lib/firestore-api.ts`. | PY-055, PY-056, PY-089, PY-090, EMU-PY-01, EMU-QA-31, EMU-QA-34. Files: `test_safety_delivery.py`, `test_safety_emulator.py`, `test_pytest_safety_and_reminders.py`, `test_pytest_stage3_security_and_retry.py`. | Safety-critical response, reliability, auditability. | **NO TEST** for physical/mobile panic button UX and live end-to-end staff notification latency. |
| FR-3.2.3.1 | Utilize AI to suggest SMART goals | Implemented with caveats (Cohere used; env/doc mismatch noted). Source: `backend/routers/ai_insights.py`, `docs/TEST_PROGRESS.md` Stage 1b. | PY-031 (IEP malformed JSON/fallback/next-goal error path), EMU-QA-25/QA-26/QA-28/QA-29 (IEP workflow/rules). Files: `test_pytest_clinical_and_ai.py`, `qa/workflows.test.cjs`. | AI-assisted planning, robustness, safety/fallback. | **NO TEST** for SMART quality of generated goals (content quality), real Cohere integration. |
| FR-3.2.3.2 | Allow transition to clinical milestones | Implemented (milestone observations/mastery workflows). Source: `frontend/lib/firestore-api.ts` (`milestoneObservationsDb`), `backend/routers/regression.py`. | PY-032..PY-044, EMU-PY-03, EMU-QA-20/QA-27. Files: `test_regression.py`, `test_regression_emulator.py`, `test_pytest_clinical_and_ai.py`, `qa/workflows.test.cjs`. | Clinical workflow support, traceability. | **NO TEST** for milestone transition UI/role UX. |
| FR-3.2.3.3 | Detect conflicting goals | Implemented (goal conflict detection utility). Source: `frontend/lib/goal-conflicts.ts` (referenced by SRS implementation status), `docs/SRS_IMPLEMENTATION_STATUS.md`. | EMU-QA-25? (SMART completeness/prompts only; not conflict). **NO TEST** in CSV for conflict detection. Files: no backend test file for `goal-conflicts`. | Clinical decision support, validation. | **NO TEST** for goal conflict detector (unit/UI). |
| FR-3.2.4.1 | Enable daily care logging | Implemented. Source: `backend/routers/daily_care.py`, `frontend/lib/firestore-api.ts`. | PY-025..PY-028. Files: `test_pytest_clinical_and_ai.py`. | Functional correctness, data integrity. | **NO TEST** for UI/e2e daily care submission flow. |
| FR-3.2.4.2 | Generate Daily Digest for parents | Implemented/Partial evidence (parent read-only digest stated; UI not covered by backend tests). Source: `README.md`, `docs/SRS.md` FR-3.2, `frontend/app/dashboard/daily-care/page.tsx` (exists). | **NO TEST** in CSV. Related indirect: PY-025..PY-028 (journal storage only). | User communication, role-based access. | **NO TEST** for digest generation/presentation and parent-only view. |
| FR-3.2.4.3 | Allow video sharing for tele-therapy | Implemented with config constraints (Storage/FFmpeg/Gemini config dependent). Source: `backend/routers/progress_videos.py`, `frontend/lib/teletherapy-api.ts`, `README.md`. | PY-083..PY-088, PY-079 (teletherapy token context only). Files: `test_pytest_payments_teletherapy_files.py`. | Secure media sharing, privacy, integration. | **NO TEST** for actual video upload/playback UI, Storage rules for video objects (storage.rules denies all; backend mediates) end-to-end emulator. |
| FR-3.2.5.1 | Display skill-mastery percentages | Implemented. Source: `docs/SRS.md` FR-5.3/5.4, `backend/routers/regression.py`, `frontend` progress/IEP views. | PY-032..PY-044. Files: `test_regression.py`, `test_pytest_clinical_and_ai.py`. | Progress measurement, transparency. | **NO TEST** for percentage display/chart UI. |
| FR-3.2.5.2 | Maintain secure medical profile database | Implemented. Source: `firestore.rules` medicalProfile rules, `frontend/lib/firestore-api.ts` studentsDb.getMedical/updateMedical. | PY-024, EMU-QA-07/QA-08/QA-12/QA-16 (rules/workflows touching medical/profile access). Files: `test_pytest_auth_and_access.py`, `qa/rules.test.cjs`, `qa/workflows.test.cjs`. | Security, privacy, data integrity. | **NO TEST** for medical profile field-level validation/encryption-at-rest claims (encryption is platform-level, not app-level). |
| FR-3.2.5.3 | Provide immediate real-time medical data access | Partial (Stage 1b: medical profile uses one-shot `getDoc` rather than live `onSnapshot`). Source: `docs/TEST_PROGRESS.md` Stage 1b ("FR-3.2.5.3 ... one-shot getDoc rather than live onSnapshot"), `frontend/lib/firestore-api.ts` (`getMedical` uses `getDoc`). | **NO TEST**. | Realtime usability, data freshness. | **NO TEST** and implementation is partial (not realtime). |

## C. Cross-cutting gaps / unverified items (from sources)

- Superseded by the note at the top of Appendix B: Playwright e2e tests were run in Stage 4 for the flows listed there. UI flows for IEP Builder, Fees & Billing, Documents & Reports, Messaging, Teletherapy, Home Plan, Audit Log and PWA install have no e2e test.
- `docs/TEST_PROGRESS.md` notes emulator QA (`qa/`) blocked locally in Stage 1 but executed in Stage 2 (35 Node tests passed) in the recorded environment; current environment was not re-run here.
- `SRS_IMPLEMENTATION_STATUS.md` contains stale/older CI/test-count statements relative to Stage 2/3 logs (not re-verified by running tests in this task).
- Real Firebase/Auth/Storage/Safepay/SMTP/AI-provider integrations are config-dependent; local mock-mode behavior is not proof of production behavior (source: `docs/TEST_PROGRESS.md`, `README.md`).
- Manual/UAT evidence remains incomplete per source docs (`docs/TEST_PROGRESS.md` BUG-06, `docs/SRS_IMPLEMENTATION_STATUS.md`).

## Test file name index (real files)

Backend/unit/integration (pytest/unittest): `backend/tests/test_api_security.py`, `test_appointment_reminders.py`, `test_caregiver_access.py`, `test_documents.py`, `test_file_storage.py`, `test_identity_initialization.py`, `test_iep_access.py`, `test_medication_monitor.py`, `test_payments.py`, `test_pytest_auth_and_access.py`, `test_pytest_clinical_and_ai.py`, `test_pytest_payments_teletherapy_files.py`, `test_pytest_safety_and_reminders.py`, `test_pytest_stage3_security_and_retry.py`, `test_regression.py`, `test_regression_emulator.py`, `test_safety_delivery.py`, `test_safety_emulator.py`, `test_teletherapy_provider.py`.

Emulator/QA (Node): `qa/rules-matrix.test.cjs`, `qa/rules.test.cjs`, `qa/workflows.test.cjs`, `qa/safety-emulator.test.cjs`.

Manual workbook (not CSV IDs): `special_care_360_testing/Special_Care_360_Testing_Report_FYP.xlsx` (mentioned by `docs/TEST_PROGRESS.md`; contains TC-* cases including unexecuted ones). 





## Appendix C: Additional Observations (not yet logged as BUG IDs)
These come from manual visual checks and observation tests on local emulators with synthetic data. They are recorded for transparency and are not counted in the bug ledger above.
1. Responsive overflow, visual check: of the 22 combinations flagged by the script, 3 screenshots were checked by eye at 375 px. Parent Students page: confirmed (long teacher/therapist IDs run outside their boxes and the profile tab bar is cut off). Admin Panel: the tab bar is cut off on the right (Low). Teacher Documents & Reports: no visible cut-off, so that flag is unconfirmed. The remaining flagged combinations were not checked visually.
2. The parent's Students profile shows raw teacher and therapist user IDs instead of names (docs/screenshots/resp-parent-Students-375.png). Empty date of birth, age and diagnosis fields come from sparse seed data and are not defects.
3. Silent login failure (candidate, Medium): with the Auth and Firestore emulators stopped (same process, so not a Firestore-only outage), teacher login stayed on the login page with no visible message. The cause in source was not checked.
4. Panic alert sender message: the sender sees "Alert Recorded - Delivery Unconfirmed" immediately, both when the backend is up (delivery later confirmed in Firestore) and when it is down. Whether the heading updates later on screen was not verified.
5. BUG-12 context from code reading (frontend/lib/firestore-api.ts, around lines 1392-1456): the frontend lists regression alerts from Firestore first (subject to Firestore rules), then also calls GET /api/regression/alerts with the centerId passed in by the calling page and merges the results, then merges alerts cached in localStorage. Failures in each source are silently ignored (empty catch blocks). The probe sent another centre's centerId directly to the API, so the leak was shown by a direct authenticated request, not through normal UI use. The probe's attacker account belonged to centre "center-001". The Stage 3 finding notes that the centre mismatch check is skipped for demo/default centre IDs, and the probe did not use a non-default centre ID, so the scope of the leak (default centre only, or any centre) is not established.

