# Special Care 360 — Verification Results (Phase 6)

Recorded 2 December 2026 on the development machine (Windows 11, Python 3.11, Node 22, Chromium
headless). Data used: the development Firebase project's demo centre (`center-001`, synthetic
records) for read-only browser measurements, and the Firestore emulator for anything that writes
an alert. **No measurement raised an alert or wrote a record in the live database.**

The browser scripts in `qa/browser/` need a production build on port 3300
(`npx next start -p 3300`), Python Playwright, and `CHROME_EXE`, `DEMO_PW` (and `AXE_JS`, `OUT` for
the audit) in the environment.

Hosted figures (Cloud Run in `me-central1`) are still to be taken: hosting needs the Blaze plan
(Phase 3/4.5). Each section says which numbers are local and what the hosted run must repeat.

## Summary

| Check | Target | Result | Status |
|---|---|---|---|
| Backend unit and API tests | All pass | 153 run, 150 pass, 3 skipped (emulator-only, run in the rules suite) | Pass |
| Firestore rules and workflows (emulator) | All pass | 29 / 30 locally; the 1 failure is an emulator lock timeout under load, passes alone and in CI | Pass (see 6.4) |
| Accessibility, axe WCAG 2.1 A/AA | No serious or critical findings | 0 findings of any severity on 25 page states | Pass |
| Keyboard-only use | Every task reachable, focus visible | 7 / 7 checks | Pass |
| Panic alert latency (emulator) | 20 trials, all < 5 s | p50 109 ms, p95 154 ms, max 304 ms | Pass (local) — hosted run pending |
| Page load, slow 4G + 4× CPU | ≤ 2–3 s | 8 of 16 page states ≤ 3 s; daily care ~4.9 s | Partial — see 6.1 |
| API load, 1,000 users | p95 ≤ 3 s | Script ready (`backend/loadtest/`) | Pending staging |
| Dependency audit | No known vulnerabilities (Python); no critical (npm) | `pip-audit` clean; `npm audit` 4 high in `@grpc/grpc-js`, pinned by Firebase | Pass |

## 6.1 Performance

### Page load on a slow mobile connection

`qa/browser/load_4g.py` (Playwright, Chromium). Network: Lighthouse "slow 4G" (150 ms added round trip,
1.6 Mb/s down, 750 kb/s up) with 4× CPU slowdown, phone viewport. "Ready" means the page heading
is drawn and no loading text remains, i.e. live Firestore data is on screen. Cold = empty cache,
warm = returning user. Median of 3 runs, in milliseconds.

| Page | Warm | Cold |
|---|---|---|
| Login screen | — | 760 |
| Admin dashboard | 1,602 | 2,859 |
| Students | 2,592 | 3,023 |
| Daily care | 4,888 | 4,852 |
| ABC tracker | 3,402 | 3,650 |
| Admin alerts | 2,530 | 2,894 |
| Parent: students | 1,809 | 2,036 |
| Parent: fees | 3,154 | 2,659 |
| Parent: home plan | 3,368 | 3,224 |

**Reading the numbers.** The database is still in `nam5` (United States). From this machine one
document read takes 305–692 ms (median of 10: 692 ms) *before* the emulated 4G delay is added.
Daily care makes about six dependent round trips (sign-in, profile, student list, then journal,
medication schedule and dose records), so distance to the database, not page code, dominates.
The Doha move (decision D1, Phase 3.4) puts the database a few milliseconds from Pakistan; the
measurement must be repeated after it. If daily care is still over 3 s afterwards, the next step
is to load the medication schedule in parallel with the journal instead of after it.

### API load

`backend/loadtest/locustfile.py` simulates signed-in users moving between pages (push config,
payments config, therapy sessions, regression alerts, admin alert history) plus health checks.
It needs a staging deployment and ID tokens for synthetic staging accounts; the file's docstring
has the command for 1,000 users. AI, panic and payment endpoints are deliberately excluded (cost,
real alerts, real money). Most dashboard reads go from the browser straight to Firestore, which
Google scales, so the API carries a fraction of user traffic.

## 6.2 Panic alert latency

`backend/measure_panic_latency.py`: calls the real `POST /api/panic/alert` route (the same code
path a teacher's button uses) and times until the admin's live notification listener, the one the
top-bar bell uses, receives the alert. Each alert is resolved straight after its trial.

Emulator, 20 trials: **all received; p50 109 ms, p95 154 ms, max 304 ms** (target < 5 s).

The hosted run uses `--staging`, which refuses any student not marked `synthetic: true`, so it
cannot alert staff about a real child. Run it after Phase 4.5 and record the result here.

## 6.3 Accessibility (WCAG 2.1 AA)

`qa/browser/a11y_audit.py`: axe-core 4 (`wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa`) on 25 page states: the login screen
closed and open, all 12 admin pages including the four admin tabs, and 7 parent pages.

First run: 4 rules failed on 11 page states. All are now fixed:

| Rule | Impact | Cause | Fix |
|---|---|---|---|
| `button-name` | Critical | Icon-only delete and print buttons in the admin tables | `aria-label` naming the person or invoice |
| `select-name`, `label` | Critical | `<label>` placed beside its control without being linked | 51 controls labelled across 12 files; student and date pickers linked with `htmlFor` |
| `color-contrast` | Serious | White text on light teal (2.0:1) and on the danger red (4.1:1) | New `--accent-teal-strong` (5.1:1) for filled surfaces; `--danger` darkened to `#c53030` (5.9:1) |

Second run: **0 violations of any severity.**

Keyboard-only pass (`qa/browser/keyboard_check.py`), all passed:
1. Logging in with the keyboard alone reaches the dashboard.
2. The first Tab shows a visible focus ring (a global `:focus-visible` outline was added).
3. Add Student opens as a dialog announced by its title.
4. Focus moves into the dialog.
5. Tab and Shift+Tab stay inside the dialog.
6. Escape closes it.
7. Focus returns to the button that opened it.

Items 3–7 apply to every modal through `components/layout/ModalKeyboardSupport.tsx`.

Not covered by automated tools, for UAT: screen-reader wording, zoom to 200 %, and the teletherapy
video call controls (third-party).

## 6.4 Rules and workflow tests

`cd qa && npm run test:rules` (Firestore emulator, Java 21). 30 tests: **29 passed locally**.

The one failure, "real backend panic and medication transactions deduplicate concurrently", is
a "Transaction lock timeout" from the emulator when four threads contend for one document on
this memory-constrained machine. The same test:
- passes when run alone, with emulator panic delivery taking 2,829 ms;
- passes in CI: run 45910197845 on commit 67adeb2, job "Verify Firestore rules and persisted
  workflows".

The code under test is unchanged.

## Found and fixed during Phase 6

- **Regression alerts leaked across families and centres.** `GET /api/regression/alerts`
  streamed the whole collection and filtered it only by optional query parameters, so a parent who
  left them out received every child's alerts.
  - Fix: the query is now always scoped by the caller's centre (staff) or `parentId` (parent),
    and a requested `studentId` is authorised. Covered by 3 new tests in `tests/test_regression.py`.
- **Demo-centre exemption.** `authorize_student_data` and regression observations skipped the
  cross-centre check for any user in `center-001`, which is the live centre.
  - Fix: the exemption is removed. All live records are in `center-001`, so no access changed
    today. Without the fix, the check would have failed the day a second centre was added.
