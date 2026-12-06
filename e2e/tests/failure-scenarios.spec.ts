import { expect, test, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import path from "node:path";

/**
 * Stage 4d - Failure / edge-case scenarios (local emulators, seeded data).
 *
 * Observational only: these tests record what the UI shows. They do NOT assert
 * that the app is "good" or "correct" beyond capturing visible evidence.
 * Each test uses 20s action/wait timeouts and saves a screenshot to docs/screenshots.
 *
 * Tags:
 * - @backend-down   : run ONLY after stopping the backend (I will stop it myself).
 * - @firestore-down : run ONLY after stopping the Firestore emulator (I will stop it myself).
 *
 * Notes (source/read-only):
 * - Login page: frontend/app/page.tsx (role select, #login-email, #login-password, #login-submit; shows toasts).
 * - Panic flow: frontend/app/dashboard/panic/page.tsx + frontend/lib/firestore-api.ts (client writes panicAlerts doc to Firestore, then calls backend POST /api/panic/alert).
 * - Students page: frontend/app/dashboard/students/page.tsx (loads via studentsDb.list; shows error/alert on failure).
 */

const PASSWORD = "E2e-Pass-123!";
const ACTION_TIMEOUT = 20_000;
const SCREENSHOTS_DIR = path.join(path.resolve(process.cwd(), ".."), "docs", "screenshots");

function screenshotPath(name: string): string {
  mkdirSync(SCREENSHOTS_DIR, { recursive: true });
  return path.join(SCREENSHOTS_DIR, name);
}

async function recordObservation(page: Page, label: string, screenshotName: string): Promise<void> {
  const shot = screenshotPath(screenshotName);
  await page.screenshot({ path: shot, fullPage: true }).catch((e) => {
    console.log(`[failure-scenarios] screenshot failed (${screenshotName}): ${String(e)}`);
  });

  // Best-effort capture of visible messages/toasts/headings for the report.
  const bodyText = await page
    .locator("body")
    .innerText({ timeout: ACTION_TIMEOUT })
    .catch(() => "(could not read body text)");
  const toasts = await page
    .locator("[role='status'], [role='alert'], .toast, [data-sonner-toast]")
    .allTextContents()
    .catch(() => [] as string[]);

  console.log(`[failure-scenarios][${label}] url=${page.url()}`);
  console.log(`[failure-scenarios][${label}] screenshot=${shot}`);
  console.log(`[failure-scenarios][${label}] visible_toasts_or_alerts=${JSON.stringify(toasts)}`);
  console.log(`[failure-scenarios][${label}] body_text_excerpt=${JSON.stringify(bodyText.slice(0, 1200))}`);
}

async function gotoLogin(page: Page): Promise<void> {
  await page.goto("/", { timeout: ACTION_TIMEOUT });
  await expect(page.getByRole("heading", { name: "Special Care 360" })).toBeVisible({
    timeout: ACTION_TIMEOUT,
  });
}

async function selectTeacherRole(page: Page): Promise<void> {
  await page.getByRole("button", { name: /Teacher Login/i }).click({ timeout: ACTION_TIMEOUT });
  await expect(page.locator("#login-email")).toBeVisible({ timeout: ACTION_TIMEOUT });
}

async function loginAsTeacher(page: Page): Promise<void> {
  await gotoLogin(page);
  await selectTeacherRole(page);
  await page.locator("#login-email").fill("teacher@e2e.test", { timeout: ACTION_TIMEOUT });
  await page.locator("#login-password").fill(PASSWORD, { timeout: ACTION_TIMEOUT });
  await page.locator("#login-submit").click({ timeout: ACTION_TIMEOUT });
  await expect(page).toHaveURL(/\/dashboard\/students/, { timeout: ACTION_TIMEOUT });
}

test.describe("Stage 4d - Failure scenarios (observational)", () => {
  test.describe.configure({ mode: "parallel" });

  test("login - wrong password (teacher) shows message and app does not crash", async ({ page }) => {
    test.setTimeout(60_000);
    page.setDefaultTimeout(ACTION_TIMEOUT);
    page.setDefaultNavigationTimeout(ACTION_TIMEOUT);

    await gotoLogin(page);
    await selectTeacherRole(page);
    await page.locator("#login-email").fill("teacher@e2e.test", { timeout: ACTION_TIMEOUT });
    await page.locator("#login-password").fill("Wrong-Password-999!", { timeout: ACTION_TIMEOUT });
    await page.locator("#login-submit").click({ timeout: ACTION_TIMEOUT });

    // Observation target: visible error message (toast) and page still functional.
    const errorToast = page.getByText(/incorrect email or password\./i).first();
    const toastVisible = await errorToast.isVisible().catch(() => false);
    console.log(`[failure-scenarios][login-wrong-password] incorrect_password_toast_visible=${toastVisible}`);

    // Record that app did not crash: login heading and form still present after the attempt.
    const headingVisible = await page.getByRole("heading", { name: "Special Care 360" }).isVisible().catch(() => false);
    const formVisible = await page.locator("#login-submit").isVisible().catch(() => false);
    console.log(`[failure-scenarios][login-wrong-password] app_still_renders_login_heading=${headingVisible}`);
    console.log(`[failure-scenarios][login-wrong-password] login_form_still_visible=${formVisible}`);

    await recordObservation(page, "login-wrong-password", "fail-login-wrong-password.png");
  });

  test("login - empty form (teacher) records validation/behavior and app does not crash", async ({ page }) => {
    test.setTimeout(60_000);
    page.setDefaultTimeout(ACTION_TIMEOUT);
    page.setDefaultNavigationTimeout(ACTION_TIMEOUT);

    await gotoLogin(page);
    await selectTeacherRole(page);

    // Leave email/password empty and click submit.
    await page.locator("#login-submit").click({ timeout: ACTION_TIMEOUT });

    // Observe browser/native validation state (inputs are required in source).
    const emailMissing = await page
      .locator("#login-email")
      .evaluate((el) => (el as HTMLInputElement).validity.valueMissing)
      .catch(() => null);
    const passwordMissing = await page
      .locator("#login-password")
      .evaluate((el) => (el as HTMLInputElement).validity.valueMissing)
      .catch(() => null);
    const emailValid = await page
      .locator("#login-email")
      .evaluate((el) => (el as HTMLInputElement).checkValidity())
      .catch(() => null);

    console.log(`[failure-scenarios][login-empty-form] email_valueMissing=${String(emailMissing)}`);
    console.log(`[failure-scenarios][login-empty-form] password_valueMissing=${String(passwordMissing)}`);
    console.log(`[failure-scenarios][login-empty-form] email_checkValidity=${String(emailValid)}`);

    // Record that app did not crash / did not navigate away unexpectedly.
    const stillOnLogin = page.url().endsWith("/") || page.url().includes("127.0.0.1:3000");
    const headingVisible = await page.getByRole("heading", { name: "Special Care 360" }).isVisible().catch(() => false);
    console.log(`[failure-scenarios][login-empty-form] still_on_login_url=${stillOnLogin}`);
    console.log(`[failure-scenarios][login-empty-form] app_still_renders_login_heading=${headingVisible}`);

    await recordObservation(page, "login-empty-form", "fail-login-empty-form.png");
  });

  test("login - wrong email format records validation/message and app does not crash", async ({ page }) => {
    test.setTimeout(60_000);
    page.setDefaultTimeout(ACTION_TIMEOUT);
    page.setDefaultNavigationTimeout(ACTION_TIMEOUT);

    await gotoLogin(page);
    await selectTeacherRole(page);
    await page.locator("#login-email").fill("not-an-email", { timeout: ACTION_TIMEOUT });
    await page.locator("#login-password").fill("Some-Password-123!", { timeout: ACTION_TIMEOUT });
    await page.locator("#login-submit").click({ timeout: ACTION_TIMEOUT });

    // Observe browser validation and/or app toast.
    const emailTypeMismatch = await page
      .locator("#login-email")
      .evaluate((el) => (el as HTMLInputElement).validity.typeMismatch)
      .catch(() => null);
    const emailValid = await page
      .locator("#login-email")
      .evaluate((el) => (el as HTMLInputElement).checkValidity())
      .catch(() => null);
    const invalidEmailToast = await page.getByText(/that email address is not valid\./i).first().isVisible().catch(() => false);

    console.log(`[failure-scenarios][login-wrong-email-format] email_typeMismatch=${String(emailTypeMismatch)}`);
    console.log(`[failure-scenarios][login-wrong-email-format] email_checkValidity=${String(emailValid)}`);
    console.log(`[failure-scenarios][login-wrong-email-format] invalid_email_toast_visible=${invalidEmailToast}`);

    const headingVisible = await page.getByRole("heading", { name: "Special Care 360" }).isVisible().catch(() => false);
    const formVisible = await page.locator("#login-submit").isVisible().catch(() => false);
    console.log(`[failure-scenarios][login-wrong-email-format] app_still_renders_login_heading=${headingVisible}`);
    console.log(`[failure-scenarios][login-wrong-email-format] login_form_still_visible=${formVisible}`);

    await recordObservation(page, "login-wrong-email-format", "fail-login-wrong-email-format.png");
  });

  test("panic alert when backend is down @backend-down (record confirmation/toast)", async ({ page }) => {
    test.setTimeout(120_000);
    page.setDefaultTimeout(ACTION_TIMEOUT);
    page.setDefaultNavigationTimeout(ACTION_TIMEOUT);

    // Precondition (manual): backend stopped by operator before running this tagged test.
    await loginAsTeacher(page);

    // Navigate to Panic Alert via sidebar (real UI path).
    await page.getByRole("link", { name: /panic alert/i }).click({ timeout: ACTION_TIMEOUT });
    await expect(page).toHaveURL(/\/dashboard\/panic/, { timeout: ACTION_TIMEOUT });
    await expect(page.getByRole("heading", { name: "Step 1: Select Student" })).toBeVisible({
      timeout: ACTION_TIMEOUT,
    });

    // Step 1: select student.
    const studentButton = page.getByRole("button", { name: /E2E Student One/i }).first();
    const hasStudent = await studentButton.isVisible().catch(() => false);
    console.log(`[failure-scenarios][backend-down-panic] student_visible=${hasStudent}`);
    if (hasStudent) {
      await studentButton.click({ timeout: ACTION_TIMEOUT });
    }
    await page.getByRole("button", { name: "Next →" }).click({ timeout: ACTION_TIMEOUT });

    // Step 2: emergency type + description.
    await expect(page.getByRole("heading", { name: "Step 2: Describe Emergency" })).toBeVisible({
      timeout: ACTION_TIMEOUT,
    });
    await page.getByRole("button", { name: "Seizure", exact: true }).click({ timeout: ACTION_TIMEOUT });
    await page.locator("#panic-description").fill(`BACKEND-DOWN-E2E-${Date.now()}`, { timeout: ACTION_TIMEOUT });
    await page.getByRole("button", { name: "Next →" }).click({ timeout: ACTION_TIMEOUT });

    // Step 3: location.
    await expect(page.getByRole("heading", { name: "Step 3: Your Location" })).toBeVisible({
      timeout: ACTION_TIMEOUT,
    });
    await page.getByRole("button", { name: "Therapy Room", exact: true }).click({ timeout: ACTION_TIMEOUT });

    // Click send and record what happens.
    const sendButton = page.locator("#panic-send-btn");
    await expect(sendButton).toBeVisible({ timeout: ACTION_TIMEOUT });
    await sendButton.click({ timeout: ACTION_TIMEOUT });

    // Observe confirmation heading (any of the known outcomes) or absence.
    const confirmationHeading = page.getByRole("heading", {
      name: /Notifications Delivered|Alert Recorded — Delivery Unconfirmed|Alert Not Confirmed/,
    });
    const confirmationVisible = await confirmationHeading.isVisible({ timeout: ACTION_TIMEOUT }).catch(() => false);
    const confirmationText = confirmationVisible
      ? ((await confirmationHeading.textContent().catch(() => "")) ?? "").trim()
      : "";
    console.log(`[failure-scenarios][backend-down-panic] confirmation_heading_visible=${confirmationVisible}`);
    console.log(`[failure-scenarios][backend-down-panic] confirmation_heading_text=${JSON.stringify(confirmationText)}`);

    // Observe any visible toast/alert text.
    const toastTexts = await page
      .locator("[role='status'], [role='alert']")
      .allTextContents()
      .catch(() => [] as string[]);
    console.log(`[failure-scenarios][backend-down-panic] toast_or_alert_texts=${JSON.stringify(toastTexts)}`);

    // Also capture body excerpt for evidence of error states.
    const stillOnPanicOrResult = page.url().includes("/dashboard/panic");
    console.log(`[failure-scenarios][backend-down-panic] url_contains_panic=${stillOnPanicOrResult}`);

    await recordObservation(page, "backend-down-panic", "fail-backend-down-panic.png");
  });

  test("students page when Firestore is down @firestore-down (record page state)", async ({ page }) => {
    test.setTimeout(120_000);
    page.setDefaultTimeout(ACTION_TIMEOUT);
    page.setDefaultNavigationTimeout(ACTION_TIMEOUT);

    // Precondition (manual): Firestore emulator stopped by operator before running this tagged test.
    // Auth emulator may still be running (login uses Firebase Auth). If login fails because
    // Auth is also down, that is itself an observed outcome.

    let loginSucceeded = false;
    try {
      await loginAsTeacher(page);
      loginSucceeded = true;
    } catch (e) {
      console.log(`[failure-scenarios][firestore-down-students] login_failed=${String(e)}`);
    }
    console.log(`[failure-scenarios][firestore-down-students] login_succeeded=${loginSucceeded}`);

    if (loginSucceeded) {
      // Navigate to Students via sidebar (click, not direct URL).
      const studentsLink = page.getByRole("link", { name: /^students$/i }).first();
      const linkVisible = await studentsLink.isVisible().catch(() => false);
      console.log(`[failure-scenarios][firestore-down-students] students_sidebar_link_visible=${linkVisible}`);
      if (linkVisible) {
        await studentsLink.click({ timeout: ACTION_TIMEOUT }).catch((e) => {
          console.log(`[failure-scenarios][firestore-down-students] students_link_click_error=${String(e)}`);
        });
      }
      await page.waitForTimeout(1500); // allow UI to settle into error/loading/empty state
    }

    // Record what the page shows: error message, blank, spinner, etc.
    const errorAlert = page.locator("[role='alert']");
    const errorVisible = await errorAlert.first().isVisible().catch(() => false);
    const errorText = errorVisible ? ((await errorAlert.first().textContent().catch(() => "")) ?? "").trim() : "";

    const loadingTextVisible = await page.getByText(/loading/i).first().isVisible().catch(() => false);
    const noStudentsVisible = await page.getByText(/no student profiles/i).first().isVisible().catch(() => false);
    const selectStudentVisible = await page.getByText(/select a student/i).first().isVisible().catch(() => false);
    const failedLoadVisible = await page.getByText(/failed to load students|could not be loaded/i).first().isVisible().catch(() => false);
    const retryVisible = await page.getByRole("button", { name: /retry loading students/i }).isVisible().catch(() => false);

    console.log(`[failure-scenarios][firestore-down-students] url=${page.url()}`);
    console.log(`[failure-scenarios][firestore-down-students] error_alert_visible=${errorVisible}`);
    console.log(`[failure-scenarios][firestore-down-students] error_alert_text=${JSON.stringify(errorText)}`);
    console.log(`[failure-scenarios][firestore-down-students] loading_text_visible=${loadingTextVisible}`);
    console.log(`[failure-scenarios][firestore-down-students] no_students_visible=${noStudentsVisible}`);
    console.log(`[failure-scenarios][firestore-down-students] select_student_visible=${selectStudentVisible}`);
    console.log(`[failure-scenarios][firestore-down-students] failed_load_text_visible=${failedLoadVisible}`);
    console.log(`[failure-scenarios][firestore-down-students] retry_button_visible=${retryVisible}`);

    await recordObservation(page, "firestore-down-students", "fail-firestore-down-students.png");
  });
});
