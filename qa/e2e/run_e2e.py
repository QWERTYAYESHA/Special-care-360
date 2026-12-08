"""End-to-end browser tests for Special Care 360 (Playwright, system Chrome).

    python qa/e2e/run_e2e.py [--base http://localhost:3005] [--out qa/e2e/results]

Needs the frontend and backend running, and DEMO_PW set to the demo accounts'
password. It signs in as each demo role and exercises the main workflows against
the demo centre. It writes only records prefixed "QA-TEST" (one ABC incident per
run) and never sends a panic alert, pays, or creates an account. Results are
written as JSON and Markdown to --out.
"""
import argparse
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from playwright.sync_api import Error as PWError, TimeoutError as PWTimeout, sync_playwright

ACCOUNTS = {r: f"{r}@specialcare360.com" for r in ("admin", "teacher", "therapist", "parent")}
QA_CHILD = "QA-TEST Child 2"
UID_RE = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b|\b[A-Za-z0-9]{28}\b")
EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF☀-➿]")
DENIED = ("permission-denied", "Missing or insufficient permissions")


class Check(Exception):
    pass


def expect(cond, msg):
    if not cond:
        raise Check(msg)


class Suite:
    def __init__(self, browser, base, out):
        self.browser, self.base, self.out = browser, base, out
        self.results = []

    def session(self, role):
        ctx = self.browser.new_context(accept_downloads=True, viewport={"width": 1366, "height": 900})
        page = ctx.new_page()
        page.set_default_timeout(30000)
        page.set_default_navigation_timeout(90000)
        page.console_errors = []
        page.on("console", lambda m: m.type in ("error", "warning") and page.console_errors.append(m.text))
        if role:
            self.login(page, role)
        return ctx, page

    def login(self, page, role, password=None):
        page.goto(self.base + "/")
        page.get_by_role("button", name=re.compile(f"{role.capitalize()} Login")).click()
        page.fill("#login-email", ACCOUNTS[role])
        page.fill("#login-password", password or os.environ["DEMO_PW"])
        page.locator("form button[type=submit]").click()
        if password is None:
            page.wait_for_url(re.compile(r"/dashboard/(admin|students)$"), timeout=45000)

    def run(self, tid, title, area, role, fn):
        start = time.time()
        ctx, page = self.session(role)
        try:
            detail = fn(page) or "as expected"
            status = "Pass"
        except (Check, PWTimeout, PWError, AssertionError) as err:
            status, detail = "Fail", str(err).splitlines()[0][:300]
            page.screenshot(path=str(self.out / f"{tid}.png"), full_page=True)
        finally:
            ctx.close()
        self.results.append({"id": tid, "title": title, "area": area, "role": role or "-", "status": status,
                             "seconds": round(time.time() - start, 1), "detail": detail})
        print(f"{tid:7} {status:4} {time.time() - start:6.1f}s  {title}" + ("" if status == "Pass" else f"  -> {detail}"))


def denied(page):
    return [e for e in page.console_errors if any(d in e for d in DENIED)]


def select_child(page, selector):
    page.wait_for_selector(f"{selector} option:has-text('{QA_CHILD}')", state="attached")
    page.select_option(selector, label=QA_CHILD)


# ── tests ────────────────────────────────────────────────────────────────────
def t_login_page(page):
    page.goto(page.base + "/")
    for r in ("Parent", "Teacher", "Therapist", "Admin"):
        expect(page.get_by_role("button", name=re.compile(f"{r} Login")).is_visible(), f"no {r} Login button")
    body = page.inner_text("body")
    expect("Caregiver" not in body, "Caregiver shown on the login page")
    expect(not re.search(r"Sign ?up|Register", body), "a sign-up option is shown")
    return "four role buttons; no Caregiver; no sign-up"


def t_wrong_password(page):
    page.suite.login(page, "teacher", password="Wrong-Pass-123")
    page.get_by_text(re.compile("Incorrect email or password")).wait_for()
    expect("/dashboard" not in page.url, "signed in with a wrong password")
    return "neutral 'Incorrect email or password.'"


def landing(path):
    def t(page):
        expect(page.url.endswith(path), f"landed on {page.url}")
        return f"landed on {path}"
    return t


def t_sidebar_calendar(page):
    page.locator("aside, nav").get_by_text("Calendar", exact=True).first.click()
    page.wait_for_url(re.compile(r"/dashboard/therapy-timeline$"))
    page.get_by_role("button", name="Week View").wait_for()
    return "Calendar link opens the therapy calendar (week view)"


def t_role_guard(page):
    page.goto(page.base + "/dashboard/admin")
    page.wait_for_url(re.compile(r"/dashboard/students$"))
    page.wait_for_timeout(2500)
    expect(not denied(page), f"{len(denied(page))} permission errors while redirecting")
    return "redirected to /dashboard/students with no permission errors"


def t_teacher_daily_care(page):
    page.goto(page.base + "/dashboard/daily-care")
    select_child(page, "#dc-student-select")
    page.wait_for_timeout(3000)
    body = page.inner_text("body")
    expect("could not be loaded" not in body.lower() and "COULD NOT LOAD" not in body, "journal failed to load")
    expect(page.get_by_role("button", name=re.compile("Save|Submit", re.I)).count() > 0, "no journal form for the teacher")
    expect(not denied(page), "permission errors on Daily Care")
    return "journal form shown; no permission errors"


def t_parent_daily_care(page):
    page.goto(page.base + "/dashboard/daily-care")
    page.get_by_text("Family View").wait_for()
    page.wait_for_timeout(3000)
    body = page.inner_text("body")
    expect("could not be loaded" not in body.lower(), "digest failed to load")
    expect(not denied(page), "permission errors on Daily Care")
    return "Family View digest loads; no permission errors"


def t_abc_consequence(page):
    page.goto(page.base + "/dashboard/abc-tracker")
    select_child(page, "#abc-student-select")
    stamp = datetime.now().strftime("%H%M%S")
    page.get_by_text("+ Log Incident").click()
    page.get_by_label("Antecedent: what happened before the behaviour").fill(f"QA-TEST antecedent {stamp}")
    page.get_by_label("Behaviour observed").fill(f"QA-TEST behaviour {stamp}")
    page.get_by_label("Consequence: how staff responded").fill(f"QA-TEST consequence {stamp}")
    page.locator(".modal-box button[type=submit], .modal-box button:has-text('Log Incident')").last.click()
    page.get_by_text(f"QA-TEST consequence {stamp}").wait_for(timeout=20000)
    return "consequence text saved and shown in the incident table"


def t_abc_ai_draft(page):
    page.goto(page.base + "/dashboard/abc-tracker")
    page.wait_for_selector("#abc-student-select option", state="attached")
    button = page.get_by_role("button", name=re.compile("Generate Deep AI Report"))
    for label in page.locator("#abc-student-select option").all_inner_texts():
        page.select_option("#abc-student-select", label=label)
        page.wait_for_timeout(2500)
        if button.count():
            break
    expect(button.count() > 0, "no student has the five observations the AI report needs")
    button.click()
    page.get_by_text(re.compile("DRAFT: generated by AI|AI service|unavailable", re.I)).first.wait_for(timeout=200000)
    body = page.inner_text("body")
    if "DRAFT: generated by AI" in body:
        expect(page.get_by_role("button", name=re.compile("Save reviewed draft")).count() == 0,
               "a teacher is offered Save to Care Plan")
        return "analysis shown under the DRAFT banner; no save for teachers"
    return "AI unavailable message shown (no invented report)"


def t_document_download(page):
    page.goto(page.base + "/dashboard/documents")
    page.wait_for_selector(f"select option:has-text('{QA_CHILD}')", state="attached")
    page.locator("select").first.select_option(label=QA_CHILD)
    button = page.locator("button[aria-label^='Download QA-TEST']").first
    button.wait_for()
    with page.expect_download(timeout=30000) as info:
        button.click()
    download = info.value
    path = download.path()
    size = Path(path).stat().st_size if path else 0
    expect(size > 0, "downloaded file is empty")
    return f"downloaded {download.suggested_filename} ({size} bytes)"


def t_fees_online_note(page):
    page.goto(page.base + "/dashboard/fees")
    page.get_by_text(QA_CHILD).first.click()
    page.get_by_text(re.compile("Pay ₨|Online payment is not available")).first.wait_for(timeout=20000)
    return page.get_by_text(re.compile("Pay ₨|Online payment is not available")).first.inner_text()[:80]


def t_admin_csv(page):
    page.get_by_role("button", name="Students", exact=True).click()
    page.get_by_text(QA_CHILD).first.wait_for()
    page.get_by_role("button", name="Reports").click()
    names = []
    for kind in ("students", "invoices", "payments"):
        with page.expect_download() as info:
            page.get_by_role("button", name=kind, exact=True).click()
        names.append(info.value.suggested_filename)
        text = Path(info.value.path()).read_text(encoding="utf-8")
        expect(text.count("\n") >= 1, f"{kind} CSV is empty")
    return "downloaded " + ", ".join(names)


def t_admin_duplicate_staff(page):
    page.get_by_role("button", name="Staff").click()
    page.get_by_role("button", name=re.compile("Add Staff")).first.click()
    box = page.locator(".modal-box")
    box.locator("input").first.fill("QA-TEST Duplicate")
    box.get_by_placeholder(re.compile("Speech Therapist")).fill("Special Educator")
    box.locator("input[type=email]").fill(ACCOUNTS["teacher"])
    box.locator("button[type=submit]").click()
    box.get_by_role("alert").wait_for(timeout=30000)
    msg = box.get_by_role("alert").inner_text()
    expect("already exists" in msg, f"unexpected message: {msg}")
    return "form shows: " + msg[:70]


def t_alert_center(page):
    page.goto(page.base + "/dashboard/admin/alerts")
    page.wait_for_timeout(5000)
    body = page.inner_text("body")
    expect(not UID_RE.search(body), "a raw id is shown: " + (UID_RE.search(body) or [""])[0])
    resolved = "Resolved" in body
    expect(not resolved or " by " in body, "resolved alerts do not name the resolver")
    return "names only; resolved alerts show who resolved them" if resolved else "no raw ids"


def t_student_overview(page):
    page.goto(page.base + "/dashboard/students")
    page.get_by_text(QA_CHILD).first.click()
    page.get_by_text("Therapist(s)").wait_for()
    body = page.inner_text("main") if page.locator("main").count() else page.inner_text("body")
    expect("Center ID" not in body, "Center ID still shown")
    expect(not UID_RE.search(body), "a raw id is shown")
    return "teacher and therapist shown by name; no ids"


def t_notifications_no_emoji(page):
    page.get_by_role("button", name=re.compile("notification", re.I)).first.click()
    page.wait_for_timeout(2500)
    panel = page.inner_text("body")
    found = EMOJI_RE.findall(panel)
    expect(not found, f"{len(found)} emoji in the notification list")
    return "no emoji in notification titles"


def t_form_labels(page):
    page.goto(page.base + "/dashboard/documents")
    page.get_by_label("Document title").wait_for()
    expect(page.get_by_label("Document title").count() == 1, "document title has no accessible name")
    page.goto(page.base + "/dashboard/abc-tracker")
    page.get_by_text("+ Log Incident").click()
    for label in ("Antecedent: what happened before the behaviour", "Behaviour observed", "Consequence: how staff responded"):
        expect(page.get_by_label(label).count() == 1, f"missing label: {label}")
    return "title and A/B/C fields have accessible names"


def t_parent_privacy(page):
    page.goto(page.base + "/dashboard/students")
    page.wait_for_timeout(4000)
    body = page.inner_text("body")
    for other in ("Zara Khan", "Omar Malik"):
        expect(other not in body, f"parent can see another family's child ({other})")
    return "parent sees only their own children"


TESTS = [
    ("E2E-01", "Login page shows the four roles only", "Authentication", None, t_login_page),
    ("E2E-02", "Wrong password gives a neutral message", "Authentication", None, t_wrong_password),
    ("E2E-03", "Admin lands on the admin dashboard", "Authentication", "admin", landing("/dashboard/admin")),
    ("E2E-04", "Teacher lands on Students", "Authentication", "teacher", landing("/dashboard/students")),
    ("E2E-05", "Therapist lands on Students", "Authentication", "therapist", landing("/dashboard/students")),
    ("E2E-06", "Parent lands on Students", "Authentication", "parent", landing("/dashboard/students")),
    ("E2E-07", "Calendar link and page", "Navigation", "teacher", t_sidebar_calendar),
    ("E2E-08", "Teacher cannot open the admin panel; no stray reads", "Access control", "teacher", t_role_guard),
    ("E2E-09", "Parent sees only their own children", "Access control", "parent", t_parent_privacy),
    ("E2E-10", "Teacher opens the daily care journal", "Daily care", "teacher", t_teacher_daily_care),
    ("E2E-11", "Parent sees the daily digest", "Daily care", "parent", t_parent_daily_care),
    ("E2E-12", "ABC incident saves all three parts", "ABC tracker", "teacher", t_abc_consequence),
    ("E2E-13", "AI behaviour report is labelled a draft", "AI", "teacher", t_abc_ai_draft),
    ("E2E-14", "Parent downloads a shared document", "Documents", "parent", t_document_download),
    ("E2E-15", "Fees page states the online payment option", "Fees", "parent", t_fees_online_note),
    ("E2E-16", "Admin downloads CSV exports", "Reports", "admin", t_admin_csv),
    ("E2E-17", "Duplicate staff email is refused with a message", "Admin", "admin", t_admin_duplicate_staff),
    ("E2E-18", "Alert Center shows names, not ids", "Alerts", "admin", t_alert_center),
    ("E2E-19", "Student overview shows names, not ids", "Students", "teacher", t_student_overview),
    ("E2E-20", "Notifications contain no emoji", "Notifications", "teacher", t_notifications_no_emoji),
    ("E2E-21", "Form fields have accessible names", "Accessibility", "teacher", t_form_labels),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:3005")
    ap.add_argument("--out", default=str(Path(__file__).parent / "results"))
    ap.add_argument("--only", nargs="*")
    args = ap.parse_args()
    if not os.environ.get("DEMO_PW"):
        sys.exit("Set DEMO_PW to the demo accounts' password.")
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        suite = Suite(browser, args.base, out)
        for tid, title, area, role, fn in TESTS:
            if args.only and tid not in args.only:
                continue

            def bound(page, fn=fn):
                page.base, page.suite = args.base, suite
                return fn(page)
            suite.run(tid, title, area, role, bound)
        browser.close()
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    passed = sum(r["status"] == "Pass" for r in suite.results)
    report = {"run_at": datetime.now().isoformat(timespec="seconds"), "base": args.base,
              "total": len(suite.results), "passed": passed, "results": suite.results}
    (out / f"e2e-{stamp}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    lines = [f"# End-to-end test report ({report['run_at']})", "",
             f"{passed} of {len(suite.results)} passed against {args.base}.", "",
             "| ID | Test | Role | Result | Time (s) | Detail |", "|---|---|---|---|---|---|"]
    lines += [f"| {r['id']} | {r['title']} | {r['role']} | {r['status']} | {r['seconds']} | {r['detail']} |"
              for r in suite.results]
    (out / f"e2e-{stamp}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n{passed}/{len(suite.results)} passed; report in {out}")
    sys.exit(0 if passed == len(suite.results) else 1)


if __name__ == "__main__":
    main()
