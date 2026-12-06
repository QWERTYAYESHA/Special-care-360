# Integration Matrix (Draft - Stage 4d)

Date drafted: 2026-12-06 (this session)  
Status: **Draft / Not executed as a new integration run.**  
Basis: source inspection (`frontend/`, `backend/`, `firestore.rules`/README/SRS references in docs) and evidence recorded in `docs/TEST_PROGRESS.md` only. No new runtime integration checks were run in this session. Where nothing was run, status is **Not verified**.

## Legend

- **Connected**: Evidence exists that this integration path worked in the documented environment.
- **Not connected**: Evidence indicates no real integration/wiring in use (or intentionally not connected).
- **Broken**: Evidence shows a failing/broken integration.
- **Not verified**: No run/evidence for this specific integration in the documented results.

## Matrix

| Integration | Status | Evidence (from `docs/TEST_PROGRESS.md`) | Notes / gaps |
|---|---|---|---|
| Frontend <-> Firestore | **Connected** (emulator evidence; with known broken case) | Stage 2/4 emulator runs used Firebase emulators; Stage 4a panic alert visibility path relied on client writing `panicAlerts` doc to Firestore and admin UI seeing it via `onSnapshot` (panic latency 10/10 passed). Stage 4b ABC Tracker e2e passed (teacher logged incident, admin saw it). Stage 4b medication e2e passed (teacher recorded dose, parent/caregiver saw read-only). Stage 4a login/dashboard timing ran on local emulators. | **Broken case recorded:** BUG-21 - Daily Care Journal cannot be opened for a day with no journal; direct REST check showed GET `dailyCareJournals/2026-12-06_s1` (non-existent doc) returned 403 for teacher while `students/s1` was allowed. Cause suspected from source/rule (`record(resource.data)` on missing doc) but not browser-console confirmed. General Firestore integration is evidenced, but this specific flow is broken. |
| Frontend <-> Auth | **Connected** (emulator evidence) | Stage 4a login e2e/timing covered all 5 roles on local emulators (admin/teacher/therapist/parent/caregiver logins; dashboard timing table). Stage 4b/4a tests logged in as seeded roles via real UI. BUG-12 probe used Firebase Auth emulator REST to sign in seeded parent (test artifact created; runtime result depends on backend env). | Evidence is on local Firebase Auth emulator with seeded synthetic users only. Real Firebase Auth project not used/verified. |
| Frontend <-> Backend | **Connected (partial)** | Stage 4a panic flow: client wrote panic alert to Firestore then called backend `POST /api/panic/alert` for fan-out (source noted in TEST_PROGRESS); panic UI showed "Alert Recorded - Delivery Unconfirmed" in runs while Firestore docs ended up `deliveryStatus="delivered"` (follow-up note explains timing/timeout observation). Frontend references `GET /api/regression/alerts` as fallback (`firestore-api.ts`), confirmed by source check in BUG-12 section. | Direct backend-dependent UI behavior not fully verified end-to-end. BUG-12 probe (frontend->backend regression alerts endpoint) artifact created but **Not Executed**; would require backend configured for same emulators. Backend-down UI behavior not run (failure-scenario test authored only). |
| Backend <-> Firestore | **Connected** (emulator/mock evidence) | Backend tests: 89 passed / 3 skipped in mock mode; emulator QA suite 35 Node tests passed against real Firestore/Storage emulators; Python emulator isolation runs 3/3 passed (safety + regression). Panic delivery follow-up: after panic e2e run, Firestore emulator check showed 10/10 panicAlerts `deliveryStatus="delivered"`, no deliveryError, stored deliveryLatencyMs min 2261 / median 2841 / max 3595. BUG-12 direct API call on local emulators returned HTTP 200 cross-centre alert (shows backend read path working but authorization broken for that case). | BUG-12 indicates backend endpoint authorization/integration behavior is **Broken** for cross-centre regression alert access (HTTP 200 returned for center-002 alert when called as center-001 parent). Placeholder/mock mode disables background loops and uses local mock DB (not emulator). |
| Storage | **Not verified** (runtime) / rules evidence only | `storage.rules` deny-all checks passed in emulator QA (`qa/rules-matrix.test.cjs` included Storage deny-all checks; QA suite 35 passed). TEST_PROGRESS notes documents/uploads return 503 without Blaze Storage + service account (Module/SRS coverage summary). | No real Firebase Storage upload/download integration run against a real bucket. Emulator rule checks passed; actual app storage flow not verified. |
| Gemini / Cohere | **Not verified** (real API) / mocked & source evidence only | Stage 2/3 pytest used mocked Cohere/Gemini HTTP. AI insights code paths exercised in mock mode (including BUG-07/BUG-11 cases). Real model/provider checks were documentation/source checks only. Progress video/AI endpoints depend on provider keys/config. | No real Gemini/Cohere network calls executed. No live API key validation/run recorded. |
| SMTP | **Not verified** (real delivery) | Panic latency follow-up: "Email delivery and real network not tested." Mock-mode tests covered SMTP missing-config/OSError paths (`test_pytest_safety_and_reminders.py` included SMTP cases). Panic alerts had delivered Firestore status in emulator run, but email delivery itself not verified. | No real SMTP send observed. |
| Safepay | **Not verified** | Module coverage states Fees & Billing (Safepay unconfigured locally). Stage 2 mock tests covered Safepay checkout/webhook logic in mock mode (including network outage `502`, signature/amount cases). | No real Safepay checkout/webhook integration run. |
| Jitsi / JaaS | **Not verified** (real service) / partial code/mock evidence | Stage 2 mock tests covered JaaS RS256 JWT minting and role claims. Module coverage lists Teletherapy as implemented (JaaS/Jitsi + Meet backup) at code level. | No real Jitsi/JaaS meeting join/token validation against live service recorded. |
| Background jobs | **Connected (local code/emulator evidence, limited)** / **Not verified in production** | `panic_delivery` retry sweeper verified by test (`process_pending_alerts` recovers pending/retry after contention). `main.py` launches panic delivery/email/medication/reminder loops; in placeholder mode background loops disabled. Emulator panic follow-up showed 10/10 panicAlerts delivered with delivery latencies recorded. Stage 3 notes retry sweeper exists in live/emulator Firestore mode. | Real scheduled/background behavior in deployed environment not verified. No live SMTP/real network delivery. Missed-dose monitoring and appointment reminders disabled in placeholder mode per boot notes; real cron/runtime operation not verified. |

## Evidence-based issue anchors (relevant)

- BUG-12 (Critical, Open): direct API call on local emulators returned HTTP 200 for cross-centre regression alert (should be denied). UI fallback reference exists.
- BUG-21 (High, Open): Daily Care Journal cannot be opened for a missing journal day; non-existent `dailyCareJournals/{date}_{student}` read returned 403 for teacher while `students/s1` allowed.
- Panic observation: sender saw "Alert Recorded - Delivery Unconfirmed" during runs, but Firestore emulator docs ended as delivered; email delivery not tested.

## Not verified / not run in this drafting step

- No new emulator/backend/frontend runtime checks were executed.
- No real external services were contacted (Gemini/Cohere, SMTP, Safepay, Jitsi/JaaS, real Firebase project).
- `e2e/tests/failure-scenarios.spec.ts` was authored but **not executed**.
