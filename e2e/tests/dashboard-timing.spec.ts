import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { appendFileSync, existsSync, mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";

/**
 * Stage 4a - dashboard timing (local emulators + production build).
 *
 * Methodology (labeled; not a production/SRS pass-fail gate):
 * - Cold run: new browser context per run (clean session/cache). Measure login submit
 *   click -> dashboard landmark visible.
 * - Warm reload: log in ONCE per role in a reused browser context, then measure 5
 *   dashboard reloads in that same context (Firebase Auth session + HTTP cache kept)
 *   until the dashboard landmark is visible. Label = "warm_reload".
 *
 * Why warm run was changed (source-verified):
 * - frontend/lib/firebase.ts initializes Firebase Auth with getAuth(app) and does not
 *   call setPersistence(). Firebase Auth Web defaults to local persistence (IndexedDB).
 * - The previous test cleared cookies/localStorage/sessionStorage but NOT IndexedDB, so
 *   after warm run 1 the session was restored from IndexedDB, the app redirected to the
 *   dashboard, and the login form never appeared (causing a hang waiting for role button).
 *
 * Timing metric: Date.now() delta around submit click / reload start to landmark visible.
 * Client-observed UI timing on local machine; NOT server-side or production measurement.
 * SRS reference (informational only): 2-3s dashboard load target. This test does NOT fail
 * on the SRS target.
 */

const PASSWORD = "E2e-Pass-123!";
const ACTION_TIMEOUT = 20_000; // explicit per action/wait so failures are fast and clear

type RoleDef = {
  key: string;
  email: string;
  roleButtonName: RegExp;
  expectedPath: RegExp;
  landmark: (page: Page) => Promise<void>;
};

const ROLES: RoleDef[] = [
  {
    key: "admin",
    email: "admin@e2e.test",
    roleButtonName: /Admin Login/i,
    expectedPath: /\/dashboard\/admin/,
    landmark: async (page: Page) => {
      // Use .first() because admin dashboard currently renders two "Admin Panel" h1 headings
      // (TopBar + admin page content). See BUG-20 in docs/TEST_PROGRESS.md.
      await expect(
        page.getByRole("heading", { name: "Admin Panel" }).first()
      ).toBeVisible({ timeout: ACTION_TIMEOUT });
    },
  },
  {
    key: "teacher",
    email: "teacher@e2e.test",
    roleButtonName: /Teacher Login/i,
    expectedPath: /\/dashboard\/students/,
    landmark: async (page: Page) => {
      await expect(page.getByText("E2E Student One").first()).toBeVisible({
        timeout: ACTION_TIMEOUT,
      });
    },
  },
  {
    key: "therapist",
    email: "therapist@e2e.test",
    roleButtonName: /Therapist Login/i,
    expectedPath: /\/dashboard\/students/,
    landmark: async (page: Page) => {
      await expect(page.getByText("E2E Student One").first()).toBeVisible({
        timeout: ACTION_TIMEOUT,
      });
    },
  },
  {
    key: "parent",
    email: "parent@e2e.test",
    roleButtonName: /Parent Login/i,
    expectedPath: /\/dashboard\/students/,
    landmark: async (page: Page) => {
      await expect(page.getByText("E2E Student One").first()).toBeVisible({
        timeout: ACTION_TIMEOUT,
      });
    },
  },
  {
    key: "caregiver",
    email: "caregiver@e2e.test",
    roleButtonName: /Caregiver Login/i,
    expectedPath: /\/dashboard\/students/,
    landmark: async (page: Page) => {
      await expect(page.getByText("E2E Student One").first()).toBeVisible({
        timeout: ACTION_TIMEOUT,
      });
    },
  },
];

type TimingRow = {
  role: string;
  run_type: "cold" | "warm_reload";
  run_index: number;
  metric: "login_submit_to_landmark_ms" | "reload_to_landmark_ms";
  ms: number;
  url_after: string;
  landmark_visible: boolean;
  environment: string;
  note: string;
};

function median(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 === 0 ? (sorted[mid - 1] + sorted[mid]) / 2 : sorted[mid];
}

function p95(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b);
  const idx = Math.min(sorted.length - 1, Math.ceil(0.95 * sorted.length) - 1);
  return sorted[idx];
}

function csvEscape(value: string | number | boolean): string {
  const s = String(value);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

const CSV_PATH = path.join(path.resolve(process.cwd(), ".."), "docs", "dashboard_timing.csv");
let csvInitialized = false;

function initCsv(): void {
  if (csvInitialized) return;
  mkdirSync(path.dirname(CSV_PATH), { recursive: true });
  const preamble = [
    "# dashboard timing - local emulators + production build (informational; NOT an SRS pass/fail gate)",
    "# cold: new browser context per run; metric=login_submit_to_landmark_ms (submit click -> landmark visible)",
    "# warm_reload: login once per role, then 5 reloads in same context (session+HTTP cache kept); metric=reload_to_landmark_ms (reload start -> landmark visible)",
    "# SRS target reference: 2-3s dashboard load (informational comparison only)",
    "role,run_type,run_index,metric,ms,url_after,landmark_visible,environment,note",
    "",
  ].join("\n");
  // Append-only: keep partial results if a run hangs/crashes. Create header only when missing.
  // Delete docs/dashboard_timing.csv before a fresh full run if you want a clean file.
  if (!existsSync(CSV_PATH)) {
    writeFileSync(CSV_PATH, preamble, "utf8");
  }
  csvInitialized = true;
}

function appendCsvRow(row: TimingRow): void {
  initCsv();
  const line =
    [
      row.role,
      row.run_type,
      row.run_index,
      row.metric,
      row.ms,
      row.url_after,
      row.landmark_visible,
      row.environment,
      row.note,
    ]
      .map(csvEscape)
      .join(",") + "\n";
  appendFileSync(CSV_PATH, line, "utf8");
}

async function loginAndMeasureCold(opts: {
  page: Page;
  role: RoleDef;
  runIndex: number;
}): Promise<TimingRow> {
  const { page, role, runIndex } = opts;

  await page.goto("/", { timeout: ACTION_TIMEOUT });
  await expect(page.getByRole("heading", { name: "Special Care 360" })).toBeVisible({
    timeout: ACTION_TIMEOUT,
  });

  await page.getByRole("button", { name: role.roleButtonName }).click({ timeout: ACTION_TIMEOUT });
  await page.locator("#login-email").fill(role.email, { timeout: ACTION_TIMEOUT });
  await page.locator("#login-password").fill(PASSWORD, { timeout: ACTION_TIMEOUT });

  const start = Date.now();
  await page.locator("#login-submit").click({ timeout: ACTION_TIMEOUT });
  await expect(page).toHaveURL(role.expectedPath, { timeout: ACTION_TIMEOUT });
  await role.landmark(page);
  const ms = Date.now() - start;

  const row: TimingRow = {
    role: role.key,
    run_type: "cold",
    run_index: runIndex,
    metric: "login_submit_to_landmark_ms",
    ms,
    url_after: page.url(),
    landmark_visible: true,
    environment: "local-emulators+production-build",
    note: "cold: new browser context per run; login submit -> landmark visible",
  };
  appendCsvRow(row);
  console.log(
    `[timing] role=${role.key} type=cold run=${runIndex} login_submit_to_landmark_ms=${ms}`
  );
  return row;
}

async function loginOnce(page: Page, role: RoleDef): Promise<void> {
  await page.goto("/", { timeout: ACTION_TIMEOUT });
  await expect(page.getByRole("heading", { name: "Special Care 360" })).toBeVisible({
    timeout: ACTION_TIMEOUT,
  });

  await page.getByRole("button", { name: role.roleButtonName }).click({ timeout: ACTION_TIMEOUT });
  await page.locator("#login-email").fill(role.email, { timeout: ACTION_TIMEOUT });
  await page.locator("#login-password").fill(PASSWORD, { timeout: ACTION_TIMEOUT });
  await page.locator("#login-submit").click({ timeout: ACTION_TIMEOUT });
  await expect(page).toHaveURL(role.expectedPath, { timeout: ACTION_TIMEOUT });
  await role.landmark(page);
}

async function measureWarmReload(opts: {
  page: Page;
  role: RoleDef;
  runIndex: number;
}): Promise<TimingRow> {
  const { page, role, runIndex } = opts;
  const start = Date.now();
  await page.reload({ waitUntil: "domcontentloaded", timeout: ACTION_TIMEOUT });
  await expect(page).toHaveURL(role.expectedPath, { timeout: ACTION_TIMEOUT });
  await role.landmark(page);
  const ms = Date.now() - start;

  const row: TimingRow = {
    role: role.key,
    run_type: "warm_reload",
    run_index: runIndex,
    metric: "reload_to_landmark_ms",
    ms,
    url_after: page.url(),
    landmark_visible: true,
    environment: "local-emulators+production-build",
    note: "warm reload: same context after one login; session+HTTP cache kept; reload -> landmark visible",
  };
  appendCsvRow(row);
  console.log(`[timing] role=${role.key} type=warm_reload run=${runIndex} reload_to_landmark_ms=${ms}`);
  return row;
}

function printSummary(roleKey: string, rows: TimingRow[]): void {
  const cold = rows.filter((r) => r.run_type === "cold").map((r) => r.ms);
  const warm = rows.filter((r) => r.run_type === "warm_reload").map((r) => r.ms);

  if (cold.length > 0) {
    console.log(
      `[summary] role=${roleKey} cold n=${cold.length} median_ms=${median(cold)} p95_ms=${p95(cold)} (SRS 2000-3000ms informational only)`
    );
  }
  if (warm.length > 0) {
    console.log(
      `[summary] role=${roleKey} warm_reload n=${warm.length} median_ms=${median(warm)} p95_ms=${p95(warm)} (SRS 2000-3000ms informational only)`
    );
  }
}

test.describe("Stage 4a - dashboard timing (local emulators + production build)", () => {
  // Per role: 5 cold logins + 1 warm login + 5 warm reloads, each action/wait capped at 20s.
  test.setTimeout(5 * 60 * 1000);

  for (const role of ROLES) {
    test(`${role.key} dashboard timing (5 cold + 5 warm reload)`, async ({ browser }) => {
      const rows: TimingRow[] = [];

      // Cold runs: new browser context per run (clean session/cache).
      for (let i = 1; i <= 5; i++) {
        const context: BrowserContext = await browser.newContext();
        const page = await context.newPage();
        try {
          const row = await loginAndMeasureCold({ page, role, runIndex: i });
          rows.push(row);
        } finally {
          await context.close();
        }
      }

      // Warm reloads: log in once, keep same context (session + HTTP cache), reload 5 times.
      const warmContext: BrowserContext = await browser.newContext();
      const warmPage = await warmContext.newPage();
      try {
        await loginOnce(warmPage, role);
        console.log(`[timing] role=${role.key} warm setup login complete; starting 5 reload measurements`);

        for (let i = 1; i <= 5; i++) {
          const row = await measureWarmReload({ page: warmPage, role, runIndex: i });
          rows.push(row);
        }
      } finally {
        await warmContext.close();
      }

      printSummary(role.key, rows);

      // Sanity checks (not SRS target): expected row counts were recorded.
      expect(rows.filter((r) => r.run_type === "cold")).toHaveLength(5);
      expect(rows.filter((r) => r.run_type === "warm_reload")).toHaveLength(5);
    });
  }
});