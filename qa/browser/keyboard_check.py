"""Keyboard-only checks: skip nothing, open a modal, trap Tab, Escape closes, focus returns."""
import os
from playwright.sync_api import sync_playwright

B = "http://127.0.0.1:3300"
ok = True


def check(name, cond):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name)


with sync_playwright() as p:
    br = p.chromium.launch(executable_path=os.environ["CHROME_EXE"])
    pg = br.new_page(viewport={"width": 1366, "height": 900})
    pg.goto(B + "/", wait_until="networkidle")
    # Log in using the keyboard only.
    pg.get_by_role("button", name="Admin Login").focus()
    pg.keyboard.press("Enter")
    pg.locator('input[type="email"]').first.focus()
    pg.keyboard.type("admin@specialcare360.com")
    pg.keyboard.press("Tab")
    pg.keyboard.type(os.environ["DEMO_PW"])
    pg.keyboard.press("Enter")
    pg.wait_for_url("**/dashboard/admin**", timeout=30000)
    check("keyboard-only login reaches the admin dashboard", True)
    pg.wait_for_timeout(3000)

    pg.keyboard.press("Tab")
    ring = pg.evaluate("getComputedStyle(document.activeElement).outlineStyle")
    check(f"first Tab shows a focus ring (outline {ring})", ring not in ("none", ""))

    tab = pg.locator("button.tab-item", has_text="Students").first
    tab.focus(); pg.keyboard.press("Enter"); pg.wait_for_timeout(1500)
    add = pg.get_by_role("button", name="Add Student").first
    add.focus(); pg.keyboard.press("Enter"); pg.wait_for_timeout(800)
    dialog = pg.get_by_role("dialog")
    check("Add Student opens as a named dialog", dialog.count() == 1 and dialog.first.get_attribute("aria-labelledby"))
    check("focus moves into the dialog", pg.evaluate("!!document.activeElement.closest('.modal-box')"))
    inside = True
    for _ in range(40):
        pg.keyboard.press("Tab")
        inside &= pg.evaluate("!!document.activeElement.closest('.modal-box')")
    pg.keyboard.press("Shift+Tab")
    inside &= pg.evaluate("!!document.activeElement.closest('.modal-box')")
    check("Tab and Shift+Tab stay inside the dialog", inside)
    pg.keyboard.press("Escape"); pg.wait_for_timeout(500)
    check("Escape closes the dialog", pg.get_by_role("dialog").count() == 0)
    check("focus returns to Add Student", pg.evaluate("document.activeElement.textContent.includes('Add Student')"))
    br.close()
print("ALL PASS" if ok else "SOME FAILED")
