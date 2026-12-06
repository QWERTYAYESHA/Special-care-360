"""Dashboard load time on Lighthouse's slow-4G profile with 4x CPU slowdown.

"Ready" = page heading rendered and no "Loading" text left, i.e. live Firestore data shown.
Cold = empty browser cache (first visit). Warm = cached app shell (returning user).
"""
import os
import statistics
import time
from playwright.sync_api import sync_playwright

B = "http://127.0.0.1:3300"
NET = dict(offline=False, latency=150, downloadThroughput=1.6 * 1024 * 1024 / 8, uploadThroughput=750 * 1024 / 8)
READY = """() => {
  const h = document.querySelector('h1, h2');
  const text = document.body.innerText;
  return !!h && !/Loading|Checking access|Signing in/i.test(text);
}"""
PAGES = {"admin": ["/dashboard/admin", "/dashboard/students", "/dashboard/daily-care", "/dashboard/abc-tracker", "/dashboard/admin/alerts"],
         "parent": ["/dashboard/students", "/dashboard/fees", "/dashboard/home-plan"]}
RUNS = 3


def throttle(page, cache_disabled):
    cdp = page.context.new_cdp_session(page)
    cdp.send("Network.enable")
    cdp.send("Network.emulateNetworkConditions", NET)
    cdp.send("Network.setCacheDisabled", {"cacheDisabled": cache_disabled})
    cdp.send("Emulation.setCPUThrottlingRate", {"rate": 4})
    return cdp


def measure(page, path):
    start = time.perf_counter()
    page.goto(B + path, wait_until="commit")
    page.wait_for_function(READY, timeout=60000, polling=100)
    return (time.perf_counter() - start) * 1000


def login(page, role):
    page.goto(B + "/", wait_until="networkidle")
    page.get_by_role("button", name=f"{role.capitalize()} Login").click()
    page.locator('input[type="email"]').first.fill(f"{role}@specialcare360.com")
    page.locator('input[type="password"]').first.fill(os.environ["DEMO_PW"])
    page.locator('form button[type="submit"]').first.click()
    page.wait_for_url("**/dashboard/**", timeout=60000)


rows = []
with sync_playwright() as p:
    br = p.chromium.launch(executable_path=os.environ["CHROME_EXE"])
    # Login screen, first visit.
    cold = []
    for _ in range(RUNS):
        ctx = br.new_context(viewport={"width": 390, "height": 844}, is_mobile=True)
        page = ctx.new_page(); throttle(page, True)
        start = time.perf_counter(); page.goto(B + "/", wait_until="commit")
        page.get_by_role("button", name="Admin Login").wait_for(timeout=60000)
        cold.append((time.perf_counter() - start) * 1000); ctx.close()
    rows.append(("login screen", "cold", cold))
    for role, paths in PAGES.items():
        ctx = br.new_context(viewport={"width": 390, "height": 844}, is_mobile=True)
        page = ctx.new_page(); login(page, role)
        for mode in ("warm", "cold"):
            cdp = throttle(page, mode == "cold")
            for path in paths:
                rows.append((f"{role} {path}", mode, [measure(page, path) for _ in range(RUNS)]))
            cdp.detach()
        ctx.close()
    br.close()

print(f"{'page':38} {'cache':5} {'median':>8} {'max':>8}   (ms, {RUNS} runs, slow 4G + 4x CPU)")
for name, mode, values in rows:
    print(f"{name:38} {mode:5} {statistics.median(values):8.0f} {max(values):8.0f}")
