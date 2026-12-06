import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { appendFileSync, existsSync, mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";

/**
 * Stage 4a - Panic alert propagation (local emulators).
 *
 * Roles (source-verified):
 * - Trigger (real UI path): teacher or therapist. Admin is allowed by backend API but the
 *   Panic Alert nav is shown only to teacher/therapist (frontend/components/layout/Sidebar.tsx:33).
 *   Backend allows teacher/therapist/admin (backend/routers/panic.py:15). Layout allows
 *   /dashboard/panic for admin/teacher/therapist (frontend/app/dashboard/layout.tsx:17-19).
 *   This test uses TEACHER as trigger.
 * - Receiver (real UI path): admin views /dashboard/admin/alerts (layout allows admin,
 *   frontend/app/dashboard/layout.tsx:17; Sidebar "Alerts" admin-only, Sidebar.tsx:31).
 *   Alerts page listens to Firestore panicAlerts via onSnapshot (frontend/app/dashboard/admin/alerts/page.tsx:45-53).
 *
 * Visibility path / backend delivery loop:
 * - frontend/lib/firestore-api.ts:628-641 writes panicAlerts/{id} directly to Firestore client-side,
 *   confirms it, then calls backend POST /api/panic/alert (firestore-api.ts:646-663) for fan-out.
 * - backend/routers/panic.py:34 dispatches fan-out synchronously in the POST handler.
 * - backend/panic_delivery.py process_pending_alerts() is the retry sweeper; main.py:89 runs it every 2s.
 * - The admin alerts page shows panicAlerts documents via onSnapshot (not notifications fan-out).
 * Therefore the backend delivery loop is NOT needed for this alert-document visibility path.
 * The backend POST is also not required for the panicAlerts document to become visible (client wrote it first).
 *
 * Metrics (per run):
 * - click_to_receiver_visible_ms: trigger click -> receiver sees unique alert description.
 * - click_to_sender_confirmation_ms: trigger click -> sender confirmation heading visible.
 * Timer starts immediately before clicking #panic-send-btn.
 * Receiver visibility and sender confirmation are awaited concurrently.
 *
 * SRS target reference: 5s for receiver visibility (informational comparison only; test does not fail on SRS target).
 */

const PASSWORD = "E2e-Pass-123!";
const ACTION_TIMEOUT = 20_000;
const RUNS = 10;

type PanicRow = {
  run_index: number;
  trigger_role: string;
  receiver_role: string;
  click_to_receiver_visible_ms: number | "";
  click_to_sender_confirmation_ms: number | "";
  confirmation_heading_text: string;
  status: "pass" | "fail";
  error: string;
  description: string;
  receiver_url: string;
  environment: string;
  note: string;
};

const CSV_PATH = path.join(path.resolve(process.cwd(), ".."), "docs", "panic_latency.csv");
let csvInitialized = false;

function csvEscape(value: string | number | boolean): string {
  const s = String(value);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

function initCsv(): void {
  if (csvInitialized) return;
  mkdirSync(path.dirname(CSV_PATH), { recursive: true });
  if (!existsSync(CSV_PATH)) {
    const preamble = [
      "# panic alert latency - local emulators (informational; NOT an SRS pass/fail gate)",
      "# trigger=teacher via /dashboard/panic UI; receiver=admin via /dashboard/admin/alerts onSnapshot",
      "# metric: click_to_receiver_visible_ms (primary, SRS 5s informational target); click_to_sender_confirmation_ms also recorded",
      "# timer starts immediately before clicking #panic-send-btn; receiver+sender waits run concurrently",
      "# backend delivery loop NOT required for panicAlerts doc visibility; client writes panicAlerts doc before backend fan-out",
      "# SRS target reference: 5000ms (5s) informational comparison only for click_to_receiver_visible_ms",
      "run_index,trigger_role,receiver_role,click_to_receiver_visible_ms,click_to_sender_confirmation_ms,confirmation_heading_text,status,error,description,receiver_url,environment,note",
      "",
    ].join("\n");
    writeFileSync(CSV_PATH, preamble, "utf8");
  }
  csvInitialized = true;
}

function appendCsvRow(row: PanicRow): void {
  initCsv();
  const line =
    [
      row.run_index,
      row.trigger_role,
      row.receiver_role,
      row.click_to_receiver_visible_ms,
      row.click_to_sender_confirmation_ms,
      row.confirmation_heading_text,
      row.status,
      row.error,
      row.description,
      row.receiver_url,
      row.environment,
      row.note,
    ]
      .map(csvEscape)
      .join(",") + "\n";
  appendFileSync(CSV_PATH, line, "utf8");
}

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

async function login(page: Page, opts: { roleButton: RegExp; email: string; password: string; expectedPath: RegExp; landmark: RegExp }): Promise<void> {
  await page.goto("/", { timeout: ACTION_TIMEOUT });
  await expect(page.getByRole("heading", { name: "Special Care 360" })).toBeVisible({ timeout: ACTION_TIMEOUT });
  await page.getByRole("button", { name: opts.roleButton }).click({ timeout: ACTION_TIMEOUT });
  await page.locator("#login-email").fill(opts.email, { timeout: ACTION_TIMEOUT });
  await page.locator("#login-password").fill(opts.password, { timeout: ACTION_TIMEOUT });
  await page.locator("#login-submit").click({ timeout: ACTION_TIMEOUT });
  await expect(page).toHaveURL(opts.expectedPath, { timeout: ACTION_TIMEOUT });
  await expect(page.getByRole("heading", { name: opts.landmark }).first()).toBeVisible({ timeout: ACTION_TIMEOUT });
}

async function fillPanicForm(page: Page, runIndex: number): Promise<string> {
  const description = `E2E-PANIC-RUN-${runIndex}-${Date.now()}`;

  await expect(page.getByRole("heading", { name: "Step 1: Select Student" })).toBeVisible({ timeout: ACTION_TIMEOUT });

  // Step 1: select seeded student (E2E Student One).
  await expect(page.getByRole("button", { name: /E2E Student One/i }).first()).toBeVisible({ timeout: ACTION_TIMEOUT });
  await page.getByRole("button", { name: /E2E Student One/i }).first().click({ timeout: ACTION_TIMEOUT });
  await page.getByRole("button", { name: "Next →" }).click({ timeout: ACTION_TIMEOUT });

  // Step 2: emergency type + description.
  await expect(page.getByRole("heading", { name: "Step 2: Describe Emergency" })).toBeVisible({ timeout: ACTION_TIMEOUT });
  await page.getByRole("button", { name: "Seizure", exact: true }).click({ timeout: ACTION_TIMEOUT });
  await page.locator("#panic-description").fill(description, { timeout: ACTION_TIMEOUT });
  await page.getByRole("button", { name: "Next →" }).click({ timeout: ACTION_TIMEOUT });

  // Step 3: location.
  await expect(page.getByRole("heading", { name: "Step 3: Your Location" })).toBeVisible({ timeout: ACTION_TIMEOUT });
  await page.getByRole("button", { name: "Therapy Room", exact: true }).click({ timeout: ACTION_TIMEOUT });
  await expect(page.locator("#panic-location")).toHaveValue("Therapy Room", { timeout: ACTION_TIMEOUT });

  return description;
}

async function resetSenderForNextRun(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Send Another" }).click({ timeout: ACTION_TIMEOUT });
  await expect(page.getByRole("heading", { name: "Step 1: Select Student" })).toBeVisible({ timeout: ACTION_TIMEOUT });
}

function errorMessage(err: unknown): string {
  if (err instanceof Error) return err.message;
  return String(err);
}

test.describe("Stage 4a - panic alert latency (local emulators)", () => {
  test.setTimeout(10 * 60 * 1000);

  test("teacher triggers panic; admin sees alert (10 runs)", async ({ browser }) => {
    const triggerContext: BrowserContext = await browser.newContext();
    const receiverContext: BrowserContext = await browser.newContext();
    const triggerPage: Page = await triggerContext.newPage();
    const receiverPage: Page = await receiverContext.newPage();
    const rows: PanicRow[] = [];

    try {
      // Login receiver (admin) and open alerts page.
      await login(receiverPage, {
        roleButton: /Admin Login/i,
        email: "admin@e2e.test",
        password: PASSWORD,
        expectedPath: /\/dashboard\/admin/,
        landmark: /Admin Panel/,
      });
      await receiverPage.getByRole("link", { name: "Alerts", exact: true }).click({ timeout: ACTION_TIMEOUT }); await expect(receiverPage).toHaveURL(/\/dashboard\/admin\/alerts/, { timeout: ACTION_TIMEOUT });
      await expect(receiverPage.getByRole("button", { name: "all", exact: true })).toBeVisible({ timeout: ACTION_TIMEOUT });

      // Login trigger (teacher) and open panic page.
      await login(triggerPage, {
        roleButton: /Teacher Login/i,
        email: "teacher@e2e.test",
        password: PASSWORD,
        expectedPath: /\/dashboard\/students/,
        landmark: /Students|Select a Student/i,
      });
      // Teacher is allowed to /dashboard/panic (layout.tsx:18, sidebar.tsx:33).
      await triggerPage.getByRole("link", { name: /Panic Alert/ }).click({ timeout: ACTION_TIMEOUT }); await expect(triggerPage).toHaveURL(/\/dashboard\/panic/, { timeout: ACTION_TIMEOUT });

      for (let i = 1; i <= RUNS; i++) {
        let description = `E2E-PANIC-RUN-${i}-setup-failed`;
        let senderMs: number | "" = "";
        let receiverMs: number | "" = "";
        let confirmationText = "";
        let runError = "";
        let status: "pass" | "fail" = "pass";

        try {
          description = await fillPanicForm(triggerPage, i);

          const confirmationHeading = triggerPage.getByRole("heading", {
            name: /Notifications Delivered|Alert Recorded — Delivery Unconfirmed|Alert Not Confirmed/,
          });
          const receiverAlert = receiverPage.getByText(description, { exact: true });

          // Start timer immediately before clicking the panic send button.
          const startMs = Date.now();
          await triggerPage.locator("#panic-send-btn").click({ timeout: ACTION_TIMEOUT });

          // Wait for receiver visibility and sender confirmation concurrently (so one does not inflate the other).
          const senderPromise = (async (): Promise<{ ms: number; text: string }> => {
            await expect(confirmationHeading).toBeVisible({ timeout: ACTION_TIMEOUT });
            return {
              ms: Date.now() - startMs,
              text: ((await confirmationHeading.textContent()) ?? "").trim(),
            };
          })();

          const receiverPromise = (async (): Promise<{ ms: number }> => {
            await expect(receiverAlert).toBeVisible({ timeout: ACTION_TIMEOUT });
            return { ms: Date.now() - startMs };
          })();

          const [senderResult, receiverResult] = await Promise.allSettled([senderPromise, receiverPromise]);

          if (senderResult.status === "fulfilled") {
            senderMs = senderResult.value.ms;
            confirmationText = senderResult.value.text;
          } else {
            runError += `sender_confirmation: ${errorMessage(senderResult.reason)}; `;
          }

          if (receiverResult.status === "fulfilled") {
            receiverMs = receiverResult.value.ms;
          } else {
            runError += `receiver_visible: ${errorMessage(receiverResult.reason)}; `;
          }

          if (senderResult.status === "rejected" || receiverResult.status === "rejected") {
            status = "fail";
          }
        } catch (err) {
          status = "fail";
          runError += `run_error: ${errorMessage(err)}; `;
        }

        const row: PanicRow = {
          run_index: i,
          trigger_role: "teacher",
          receiver_role: "admin",
          click_to_receiver_visible_ms: receiverMs,
          click_to_sender_confirmation_ms: senderMs,
          confirmation_heading_text: confirmationText,
          status,
          error: runError.trim(),
          description,
          receiver_url: receiverPage.url(),
          environment: "local-emulators",
          note:
            "timer started immediately before #panic-send-btn click; receiver visibility and sender confirmation awaited concurrently; backend delivery loop not required for panicAlerts doc visibility",
        };
        rows.push(row);
        appendCsvRow(row);
        console.log(
          `[panic-latency] run=${i} status=${status} click_to_receiver_visible_ms=${receiverMs} click_to_sender_confirmation_ms=${senderMs} confirmation="${confirmationText}"${runError ? ` error="${runError.trim()}"` : ""}`
        );

        if (status === "fail") {
          throw new Error(`Panic latency run ${i} failed: ${runError.trim()}`);
        }

        if (i < RUNS) {
          try {
            await resetSenderForNextRun(triggerPage);
          } catch (err) {
            const resetError = `reset_failed_after_run_${i}: ${errorMessage(err)}`;
            console.log(`[panic-latency] ${resetError}`);
            throw new Error(resetError);
          }
        }
      }

      const receiverValues = rows
        .map((r) => r.click_to_receiver_visible_ms)
        .filter((v): v is number => typeof v === "number");
      if (receiverValues.length > 0) {
        const med = median(receiverValues);
        const p = p95(receiverValues);
        const max = Math.max(...receiverValues);
        console.log(
          `[panic-latency-summary] n=${receiverValues.length} click_to_receiver_visible_ms median_ms=${med} p95_ms=${p} max_ms=${max} srs_target_ms=5000 (informational only)`
        );
        console.log(
          `[panic-latency-summary] comparison_to_5s_srs (click_to_receiver_visible_ms): median=${med <= 5000 ? "<=5000ms" : ">5000ms"} p95=${p <= 5000 ? "<=5000ms" : ">5000ms"} max=${max <= 5000 ? "<=5000ms" : ">5000ms"}`
        );
      } else {
        console.log("[panic-latency-summary] no successful click_to_receiver_visible_ms values recorded");
      }

      // Sanity check only (not SRS target): all 10 runs recorded.
      expect(rows).toHaveLength(RUNS);
      expect(rows.every((r) => r.status === "pass")).toBe(true);
    } finally {
      await triggerContext.close();
      await receiverContext.close();
    }
  });
});



