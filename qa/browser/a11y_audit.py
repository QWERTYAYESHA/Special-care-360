"""axe-core WCAG 2.1 A/AA audit of every page, as admin and parent."""
import json
import os
import sys
from collections import defaultdict

from playwright.sync_api import sync_playwright

BASE = os.environ.get("BASE", "http://127.0.0.1:3300")
AXE = os.environ["AXE_JS"]
PW = os.environ["DEMO_PW"]
OUT = os.environ["OUT"]
PAGES = {
    "admin": ["/dashboard/admin", "/dashboard/admin/alerts", "/dashboard/students", "/dashboard/daily-care",
              "/dashboard/abc-tracker", "/dashboard/iep-builder", "/dashboard/teletherapy", "/dashboard/home-plan",
              "/dashboard/therapy-timeline", "/dashboard/messages", "/dashboard/documents", "/dashboard/panic"],
    "parent": ["/dashboard/students", "/dashboard/fees", "/dashboard/home-plan", "/dashboard/teletherapy",
               "/dashboard/messages", "/dashboard/documents", "/dashboard/daily-care"],
}
TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]


def audit(page, label, results):
    page.add_script_tag(path=AXE)
    found = page.evaluate("tags => axe.run(document, {runOnly: {type: 'tag', values: tags}}).then(r => r.violations.map(v => ({id: v.id, impact: v.impact, help: v.help, nodes: v.nodes.slice(0, 5).map(n => n.target.join(' ')), count: v.nodes.length})))", TAGS)
    results[label] = found
    worst = [v for v in found if v["impact"] in ("serious", "critical")]
    print(f"{label:42} {len(found):2} rules violated, {len(worst)} serious/critical")


def tab(page, name):
    button = page.locator("button.tab-item", has_text=name)
    if button.count():
        button.first.click()
        page.wait_for_timeout(1200)


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ["CHROME_EXE"])
    results = {}
    page = browser.new_page()
    page.goto(BASE + "/", wait_until="networkidle")
    audit(page, "login", results)
    page.get_by_role("button", name="Admin Login").click()
    page.wait_for_timeout(500)
    audit(page, "login (admin form open)", results)
    page.close()
    for role, paths in PAGES.items():
        ctx = browser.new_context(viewport={"width": 1366, "height": 900})
        page = ctx.new_page()
        page.goto(BASE + "/", wait_until="networkidle")
        page.get_by_role("button", name=f"{role.capitalize()} Login").click()
        page.locator('input[type="email"]').first.fill(f"{role}@specialcare360.com")
        page.locator('input[type="password"]').first.fill(PW)
        page.locator('form button[type="submit"]').first.click()
        page.wait_for_url("**/dashboard/**", timeout=30000)
        for path in paths:
            page.goto(BASE + path, wait_until="domcontentloaded")
            try:
                page.wait_for_load_state("networkidle", timeout=12000)
            except Exception:
                pass
            page.wait_for_timeout(2000)
            audit(page, f"{role} {path}", results)
            if path == "/dashboard/admin":
                for name in ("Students", "Fees", "Staff", "Reports"):
                    tab(page, name)
                    audit(page, f"{role} {path} [{name}]", results)
        ctx.close()
    browser.close()

json.dump(results, open(OUT, "w"), indent=1)
summary = defaultdict(lambda: {"impact": None, "pages": 0, "nodes": 0, "help": ""})
for label, violations in results.items():
    for v in violations:
        s = summary[v["id"]]
        s.update(impact=v["impact"], help=v["help"])
        s["pages"] += 1
        s["nodes"] += v["count"]
print("\nBY RULE")
for rule, s in sorted(summary.items(), key=lambda kv: ("critical", "serious", "moderate", "minor").index(kv[1]["impact"] or "minor")):
    print(f"  {s['impact']:9} {rule:32} pages={s['pages']:2} nodes={s['nodes']:3}  {s['help']}")
