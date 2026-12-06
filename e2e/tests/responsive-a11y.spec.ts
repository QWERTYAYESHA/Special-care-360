import { expect, test, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { appendFileSync, existsSync, mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";

/**
 * Stage 4c - Responsive + A11y sweep (local emulators, seeded data).
 *
 * For each role: log in, then visit every sidebar link for that role by CLICKING it.
 * At each width (375, 768, 1440): screenshot, overflow check, axe WCAG 2.1 A/AA scan.
 *
 * Findings NEVER fail the test. Every row is appended to docs/a11y_responsive.csv.
 * One test per role so one failure does not hide the others.
 *
 * Requires: @axe-core/playwright installed inside /e2e (see command in handoff).
 * Servers/emulators assumed already running.
 */

const PASSWORD = "E2e-Pass-123!";
const ACTION_TIMEOUT = 20_000;
const WIDTHS = [375, 768, 1440] as const;
const VIEWPORT_HEIGHT = 900;

const SCREENSHOTS_DIR = path.join(path.resolve(process.cwd(), ".."), "docs", "screenshots");
const CSV_PATH = path.join(path.resolve(process.cwd(), ".."), "docs", "a11y_responsive.csv");

type RoleKey = "admin" | "teacher" | "therapist" | "parent" | "caregiver";

type NavItem = { label: string; href: string };

// Source of truth: frontend/components/layout/Sidebar.tsx (NAV_ITEMS + roles).
const NAV_ITEMS: Array<NavItem & { roles: RoleKey[] }> = [
  { href: "/dashboard/students", label: "Students", roles: ["admin", "teacher", "therapist", "parent", "caregiver"] },
  { href: "/dashboard/iep-builder", label: "IEP Builder", roles: ["admin", "teacher", "therapist", "parent"] },
  { href: "/dashboard/daily-care", label: "Daily Care", roles: ["admin", "teacher", "parent", "caregiver"] },
  { href: "/dashboard/abc-tracker", label: "ABC Tracker", roles: ["admin", "teacher", "therapist", "parent", "caregiver"] },
  { href: "/dashboard/therapy-timeline", label: "Dynamic Therapy Timeline", roles: ["admin", "teacher", "therapist", "parent"] },
  { href: "/dashboard/teletherapy", label: "Teletherapy", roles: ["admin", "therapist", "teacher", "parent"] },
  { href: "/dashboard/home-plan", label: "Home Plan", roles: ["admin", "therapist", "teacher", "parent"] },
  { href: "/dashboard/messages", label: "Messages", roles: ["admin", "teacher", "therapist", "parent", "caregiver"] },
  { href: "/dashboard/documents", label: "Documents & Reports", roles: ["admin", "teacher", "therapist", "parent", "caregiver"] },
  { href: "/dashboard/fees", label: "Fees & Billing", roles: ["parent"] },
  { href: "/dashboard/admin/alerts", label: "Alerts", roles: ["admin"] },
  { href: "/dashboard/admin", label: "Admin Panel", roles: ["admin"] },
  { href: "/dashboard/panic", label: "Panic Alert", roles: ["teacher", "therapist"] },
];

const ROLE_CONFIG: Record<
  RoleKey,
  { email: string; roleButton: RegExp; expectedPath: RegExp; landingLabel: string }
> = {
  admin: {
    email: "admin@e2e.test",
    roleButton: /Admin Login/i,
    expectedPath: /\/dashboard\/admin/,
    landingLabel: "Admin Panel",
  },
  teacher: {
    email: "teacher@e2e.test",
    roleButton: /Teacher Login/i,
    expectedPath: /\/dashboard\/students/,
    landingLabel: "Students",
  },
  therapist: {
    email: "therapist@e2e.test",
    roleButton: /Therapist Login/i,
    expectedPath: /\/dashboard\/students/,
    landingLabel: "Students",
  },
  parent: {
    email: "parent@e2e.test",
    roleButton: /Parent Login/i,
    expectedPath: /\/dashboard\/students/,
    landingLabel: "Students",
  },
  caregiver: {
    email: "caregiver@e2e.test",
    roleButton: /Caregiver Login/i,
    expectedPath: /\/dashboard\/students/,
    landingLabel: "Students",
  },
};

type Row = {
  role: string;
  page: string;
  width: number;
  overflow: boolean;
  axeViolationCount: number;
  axeViolations: string; // "ruleId|impact|nodeCount; ..."
};

const allRows: Row[] = [];

function ensureCsv(): void {
  mkdirSync(path.dirname(CSV_PATH), { recursive: true });
  if (!existsSync(CSV_PATH)) {
    writeFileSync(
      CSV_PATH,
      "role,page,width,overflow,axe_violation_count,axe_violations\n",
      "utf8"
    );
  }
}

function csvEscape(value: string): string {
  if (/[",\n]/.test(value)) return `"${value.replace(/"/g, '""')}"`;
  return value;
}

function appendRow(row: Row): void {
  ensureCsv();
  const line = [
    row.role,
    row.page,
    String(row.width),
    String(row.overflow),
    String(row.axeViolationCount),
    row.axeViolations,
  ]
    .map(csvEscape)
    .join(",");
  appendFileSync(CSV_PATH, line + "\n", "utf8");
  allRows.push(row);
}

function slugFor(label: string): string {
  return label
    .toLowerCase()
    .replace(/&/g, "and")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

function screenshotPath(role: string, pageLabel: string, width: number): string {
  mkdirSync(SCREENSHOTS_DIR, { recursive: true });
  return path.join(SCREENSHOTS_DIR, `resp-${role}-${slugFor(pageLabel)}-${width}.png`);
}

async function loginAs(page: Page, role: RoleKey): Promise<void> {
  const cfg = ROLE_CONFIG[role];
  await page.goto("/", { timeout: ACTION_TIMEOUT });
  await expect(page.getByRole("heading", { name: "Special Care 360" })).toBeVisible({
    timeout: ACTION_TIMEOUT,
  });
  await page.getByRole("button", { name: cfg.roleButton }).click({ timeout: ACTION_TIMEOUT });
  await page.locator("#login-email").fill(cfg.email, { timeout: ACTION_TIMEOUT });
  await page.locator("#login-password").fill(PASSWORD, { timeout: ACTION_TIMEOUT });
  await page.locator("#login-submit").click({ timeout: ACTION_TIMEOUT });
  await expect(page).toHaveURL(cfg.expectedPath, { timeout: ACTION_TIMEOUT });
}

async function openSidebarIfHidden(page: Page): Promise<void> {
  // At mobile width the sidebar is hidden; hamburger opens it.
  // Hamburger accessible name (source): "Open navigation menu" (TopBar.tsx #topbar-hamburger).
  const hamburger = page.getByRole("button", { name: /open navigation menu/i });
  if (await hamburger.isVisible().catch(() => false)) {
    // Only click if the sidebar link area is not already visible.
    const sidebar = page.locator("nav.sidebar");
    const isOpen = await sidebar.evaluate((el) => el.classList.contains("sidebar-open")).catch(() => false);
    if (!isOpen) {
      await hamburger.click({ timeout: ACTION_TIMEOUT });
      await expect(sidebar).toHaveClass(/sidebar-open/, { timeout: ACTION_TIMEOUT });
    }
  }
}

async function clickSidebarLink(page: Page, label: string): Promise<void> {
  await openSidebarIfHidden(page);
  const link = page.locator("nav.sidebar").getByRole("link", { name: label, exact: true });
  await expect(link).toBeVisible({ timeout: ACTION_TIMEOUT });
  await link.click({ timeout: ACTION_TIMEOUT });
}

async function checkOverflow(page: Page): Promise<boolean> {
  // Horizontal page overflow: scrollWidth > innerWidth (1px tolerance for rounding).
  return page
    .evaluate(() => {
      const doc = document.documentElement;
      return doc.scrollWidth > window.innerWidth + 1;
    })
    .catch(() => false);
}

async function runAxe(page: Page): Promise<{ count: number; summary: string }> {
  try {
    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    const violations = results.violations ?? [];
    const summary = violations
      .map((v) => `${v.id}|${v.impact ?? "unknown"}|${v.nodes?.length ?? 0}`)
      .join("; ");
    return { count: violations.length, summary };
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    // Do not fail the test; record the scan error as an informational row value.
    return { count: -1, summary: `axe-error|error|0 (${message.replace(/[;\n,]/g, " ")})` };
  }
}

function printRuleSummary(rows: Row[], role: RoleKey): void {
  const counts = new Map<string, { impact: string; violations: number; nodes: number; pages: Set<string> }>();
  for (const row of rows) {
    if (!row.axeViolations || row.axeViolationCount <= 0) continue;
    for (const part of row.axeViolations.split(";").map((s) => s.trim()).filter(Boolean)) {
      const [id, impact, nodeCountStr] = part.split("|");
      if (!id || id === "axe-error") continue;
      const nodeCount = Number(nodeCountStr) || 0;
      const key = id;
      const existing = counts.get(key);
      if (existing) {
        existing.violations += 1;
        existing.nodes += nodeCount;
        existing.pages.add(`${row.page}@${row.width}`);
      } else {
        counts.set(key, {
          impact: impact || "unknown",
          violations: 1,
          nodes: nodeCount,
          pages: new Set([`${row.page}@${row.width}`]),
        });
      }
    }
  }

  console.log(`\n[A11y summary][${role}] rule | impact | occurrences(rows) | total_nodes | affected_page@width_count`);
  if (counts.size === 0) {
    console.log(`[A11y summary][${role}] no axe violations recorded (or all scans errored).`);
    return;
  }
  for (const [id, info] of [...counts.entries()].sort((a, b) => b[1].nodes - a[1].nodes)) {
    console.log(
      `[A11y summary][${role}] ${id} | ${info.impact} | ${info.violations} | ${info.nodes} | ${info.pages.size}`
    );
  }
}

test.describe("Stage 4c - Responsive + A11y (local emulators)", () => {
  test.describe.configure({ mode: "serial" });

  for (const role of ["admin", "teacher", "therapist", "parent", "caregiver"] as const) {
    test(`${role} - responsive + axe sweep across sidebar pages`, async ({ page }) => {
      // One test per role. Generous overall timeout; individual actions/waits use 20s.
      test.setTimeout(15 * 60 * 1000);
      page.setDefaultTimeout(ACTION_TIMEOUT);
      page.setDefaultNavigationTimeout(ACTION_TIMEOUT);

      const cfg = ROLE_CONFIG[role];
      const pages = NAV_ITEMS.filter((item) => item.roles.includes(role));
      const roleRows: Row[] = [];

      await loginAs(page, role);
      // Confirm landed on the expected dashboard.
      await expect(page).toHaveURL(cfg.expectedPath, { timeout: ACTION_TIMEOUT });

      for (const nav of pages) {
        // Visit by CLICKING the sidebar link (not direct URL navigation).
        await clickSidebarLink(page, nav.label);
        await expect(page).toHaveURL(new RegExp(`${nav.href.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}`), {
          timeout: ACTION_TIMEOUT,
        });
        // Allow the page to settle (client components render).
        await page.waitForLoadState("domcontentloaded", { timeout: ACTION_TIMEOUT }).catch(() => {});
        await page.waitForTimeout(500);

        for (const width of WIDTHS) {
          await page.setViewportSize({ width, height: VIEWPORT_HEIGHT });
          // Re-open sidebar not needed for measurement; we already navigated.
          // Give layout a moment to reflow at the new width.
          await page.waitForTimeout(250);

          const shot = screenshotPath(role, nav.label, width);
          await page.screenshot({ path: shot, fullPage: true, timeout: ACTION_TIMEOUT }).catch(() => {});

          const overflow = await checkOverflow(page);
          const axe = await runAxe(page);

          const row: Row = {
            role,
            page: nav.label,
            width,
            overflow,
            axeViolationCount: axe.count,
            axeViolations: axe.summary,
          };
          appendRow(row);
          roleRows.push(row);

          console.log(
            `[responsive+a11y] role=${role} page="${nav.label}" width=${width} overflow=${overflow} axeViolations=${axe.count}`
          );
        }
      }

      printRuleSummary(roleRows, role);

      // Ensure we actually visited every sidebar link for this role.
      expect(roleRows.length).toBe(pages.length * WIDTHS.length);
    });
  }

  test.afterAll(async () => {
    // Overall summary per rule across all roles (from rows collected in this run).
    const counts = new Map<string, { impact: string; rows: number; nodes: number }>();
    for (const row of allRows) {
      if (!row.axeViolations || row.axeViolationCount <= 0) continue;
      for (const part of row.axeViolations.split(";").map((s) => s.trim()).filter(Boolean)) {
        const [id, impact, nodeCountStr] = part.split("|");
        if (!id || id === "axe-error") continue;
        const nodeCount = Number(nodeCountStr) || 0;
        const existing = counts.get(id);
        if (existing) {
          existing.rows += 1;
          existing.nodes += nodeCount;
        } else {
          counts.set(id, { impact: impact || "unknown", rows: 1, nodes: nodeCount });
        }
      }
    }
    console.log("\n[A11y summary][ALL ROLES] rule | impact | occurrences(rows) | total_nodes");
    if (counts.size === 0) {
      console.log("[A11y summary][ALL ROLES] no axe violations recorded.");
      return;
    }
    for (const [id, info] of [...counts.entries()].sort((a, b) => b[1].nodes - a[1].nodes)) {
      console.log(`[A11y summary][ALL ROLES] ${id} | ${info.impact} | ${info.rows} | ${info.nodes}`);
    }
    console.log(`[A11y summary][ALL ROLES] total rows recorded this run: ${allRows.length}`);
  });
});
