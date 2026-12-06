import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import path from "node:path";

/**
 * Stage 4b - ABC Tracker (local emulators, seeded data).
 *
 * Flow (real UI, sidebar navigation only after login):
 * 1) Teacher logs in, opens ABC Tracker via sidebar, logs an ABC incident for E2E Student One.
 * 2) Parent logs in, opens ABC Tracker via sidebar, confirms they cannot create an incident.
 * 3) Caregiver logs in, opens ABC Tracker via sidebar, confirms they cannot create an incident.
 * 4) Admin logs in, opens ABC Tracker via sidebar, confirms they can see the incident.
 *
 * Notes:
 * - CSS may capitalize button text; selectors use case-insensitive regex / role names.
 * - Navigate using sidebar links, not direct dashboard URLs.
 * - 20s timeout on every action/wait.
 * - Screenshots saved to docs/screenshots/.
 */

const PASSWORD = "E2e-Pass-123!";
const ACTION_TIMEOUT = 20_000;
const STUDENT_NAME = "E2E Student One";

const SCREENSHOTS_DIR = path.join(path.resolve(process.cwd(), ".."), "docs", "screenshots");

function screenshotPath(name: string): string {
  mkdirSync(SCREENSHOTS_DIR, { recursive: true });
  return path.join(SCREENSHOTS_DIR, name);
}

async function loginAs(
  page: Page,
  opts: {
    roleButton: RegExp;
    email: string;
    expectedPath: RegExp;
  }
): Promise<void> {
  await page.goto("/", { timeout: ACTION_TIMEOUT });
  await expect(page.getByRole("heading", { name: "Special Care 360" })).toBeVisible({
    timeout: ACTION_TIMEOUT,
  });

  await page.getByRole("button", { name: opts.roleButton }).click({ timeout: ACTION_TIMEOUT });
  await page.locator("#login-email").fill(opts.email, { timeout: ACTION_TIMEOUT });
  await page.locator("#login-password").fill(PASSWORD, { timeout: ACTION_TIMEOUT });
  await page.locator("#login-submit").click({ timeout: ACTION_TIMEOUT });

  await expect(page).toHaveURL(opts.expectedPath, { timeout: ACTION_TIMEOUT });
}

async function openAbcTrackerViaSidebar(page: Page): Promise<void> {
  // Navigate using sidebar link (not direct URL).
  const abcLink = page.getByRole("link", { name: /abc tracker/i });
  await expect(abcLink).toBeVisible({ timeout: ACTION_TIMEOUT });
  await abcLink.click({ timeout: ACTION_TIMEOUT });

  await expect(page).toHaveURL(/\/dashboard\/abc-tracker/, { timeout: ACTION_TIMEOUT });
  // Page-level confirmation: the student selector area or recent incidents section is present.
  await expect(page.getByText(/recent incidents/i).first()).toBeVisible({ timeout: ACTION_TIMEOUT });
}

async function selectStudentIfNeeded(page: Page, studentName: string): Promise<void> {
  // Page-level student selector (rendered when there is more than one student).
  const select = page.locator("#abc-student-select");
  if (await select.isVisible().catch(() => false)) {
    try {
      await select.selectOption({ label: studentName }, { timeout: ACTION_TIMEOUT });
    } catch {
      const options = select.locator("option");
      const count = await options.count();
      for (let i = 0; i < count; i++) {
        const text = (await options.nth(i).textContent()) ?? "";
        if (text.includes(studentName)) {
          const value = await options.nth(i).getAttribute("value");
          if (value) {
            await select.selectOption(value, { timeout: ACTION_TIMEOUT });
          }
          break;
        }
      }
    }
  }

  // Confirm the selected student is shown on the page.
  await expect(page.getByText(studentName).first()).toBeVisible({ timeout: ACTION_TIMEOUT });
}

test.describe("Stage 4b - ABC Tracker (local emulators)", () => {
  test.setTimeout(5 * 60 * 1000);

  test("teacher logs ABC incident, parent/caregiver cannot create, admin can see it", async ({
    browser,
  }) => {
    const antecedentText = `E2E ABC antecedent ${Date.now()}`;
    const behaviorText = `E2E ABC behavior ${Date.now()}`;
    const consequenceText = `E2E ABC consequence ${Date.now()}`;

    let teacherContext: BrowserContext | null = null;
    let parentContext: BrowserContext | null = null;
    let caregiverContext: BrowserContext | null = null;
    let adminContext: BrowserContext | null = null;

    try {
      // ── 1) Teacher logs an ABC incident ────────────────────────────────────
      teacherContext = await browser.newContext();
      const teacherPage = await teacherContext.newPage();

      await loginAs(teacherPage, {
        roleButton: /Teacher Login/i,
        email: "teacher@e2e.test",
        expectedPath: /\/dashboard\/students/,
      });

      await openAbcTrackerViaSidebar(teacherPage);
      await selectStudentIfNeeded(teacherPage, STUDENT_NAME);

      // Teacher can write: Log Incident button is visible.
      const logIncidentButton = teacherPage.locator("#abc-log-btn");
      await expect(logIncidentButton).toBeVisible({ timeout: ACTION_TIMEOUT });
      await logIncidentButton.click({ timeout: ACTION_TIMEOUT });

      // Modal opened.
      await expect(teacherPage.getByRole("heading", { name: /log abc incident/i })).toBeVisible({
        timeout: ACTION_TIMEOUT,
      });

      // Ensure the student is selected in the modal (defaults to first, but be explicit).
      const modalStudentSelect = teacherPage.locator("#abc-student");
      await expect(modalStudentSelect).toBeVisible({ timeout: ACTION_TIMEOUT });
      try {
        await modalStudentSelect.selectOption({ label: STUDENT_NAME }, { timeout: ACTION_TIMEOUT });
      } catch {
        // Fallback: select the option whose text contains the student name.
        const options = modalStudentSelect.locator("option");
        const count = await options.count();
        for (let i = 0; i < count; i++) {
          const text = (await options.nth(i).textContent()) ?? "";
          if (text.includes(STUDENT_NAME)) {
            const value = await options.nth(i).getAttribute("value");
            if (value) {
              await modalStudentSelect.selectOption(value, { timeout: ACTION_TIMEOUT });
            }
            break;
          }
        }
      }

      // Fill ABC fields (real selectors from LogIncidentModal.tsx).
      await teacherPage
        .locator('textarea[placeholder*="before the behavior"]')
        .fill(antecedentText, { timeout: ACTION_TIMEOUT });
      await teacherPage
        .locator('textarea[placeholder*="specific behavior observed"]')
        .fill(behaviorText, { timeout: ACTION_TIMEOUT });
      await teacherPage
        .locator('textarea[placeholder*="staff response"]')
        .fill(consequenceText, { timeout: ACTION_TIMEOUT });

      // Submit (real selector: #abc-submit; text "Log Incident" may be capitalized by CSS).
      const submitButton = teacherPage.locator("#abc-submit");
      await expect(submitButton).toBeVisible({ timeout: ACTION_TIMEOUT });
      await expect(submitButton).toBeEnabled({ timeout: ACTION_TIMEOUT });
      await submitButton.click({ timeout: ACTION_TIMEOUT });

      // Confirmation: success toast.
      await expect(teacherPage.getByText(/incident logged successfully/i).first()).toBeVisible({
        timeout: ACTION_TIMEOUT,
      });

      // Confirmation: the logged incident appears in the Recent Incidents table.
      await expect(teacherPage.getByText(antecedentText).first()).toBeVisible({
        timeout: ACTION_TIMEOUT,
      });

      await teacherPage.screenshot({
        path: screenshotPath("abc-teacher-logged.png"),
        fullPage: true,
      });

      await teacherContext.close();
      teacherContext = null;

      // ── 2) Parent cannot create an ABC incident ────────────────────────────
      parentContext = await browser.newContext();
      const parentPage = await parentContext.newPage();

      await loginAs(parentPage, {
        roleButton: /Parent Login/i,
        email: "parent@e2e.test",
        expectedPath: /\/dashboard\/students/,
      });

      await openAbcTrackerViaSidebar(parentPage);
      await selectStudentIfNeeded(parentPage, STUDENT_NAME);

      // Parent is read-only: no Log Incident button and no AI report button.
      await expect(parentPage.locator("#abc-log-btn")).toHaveCount(0);
      await expect(parentPage.getByRole("button", { name: /log incident/i })).toHaveCount(0);
      await expect(
        parentPage.getByRole("button", { name: /generate deep ai report|ai report needs/i })
      ).toHaveCount(0);

      await parentPage.screenshot({
        path: screenshotPath("abc-parent-readonly.png"),
        fullPage: true,
      });

      await parentContext.close();
      parentContext = null;

      // ── 3) Caregiver cannot create an ABC incident ─────────────────────────
      caregiverContext = await browser.newContext();
      const caregiverPage = await caregiverContext.newPage();

      await loginAs(caregiverPage, {
        roleButton: /Caregiver Login/i,
        email: "caregiver@e2e.test",
        expectedPath: /\/dashboard\/students/,
      });

      await openAbcTrackerViaSidebar(caregiverPage);
      await selectStudentIfNeeded(caregiverPage, STUDENT_NAME);

      // Caregiver is read-only: no Log Incident button and no AI report button.
      await expect(caregiverPage.locator("#abc-log-btn")).toHaveCount(0);
      await expect(caregiverPage.getByRole("button", { name: /log incident/i })).toHaveCount(0);
      await expect(
        caregiverPage.getByRole("button", { name: /generate deep ai report|ai report needs/i })
      ).toHaveCount(0);

      await caregiverPage.screenshot({
        path: screenshotPath("abc-caregiver-readonly.png"),
        fullPage: true,
      });

      await caregiverContext.close();
      caregiverContext = null;

      // ── 4) Admin can see the incident ──────────────────────────────────────
      adminContext = await browser.newContext();
      const adminPage = await adminContext.newPage();

      await loginAs(adminPage, {
        roleButton: /Admin Login/i,
        email: "admin@e2e.test",
        expectedPath: /\/dashboard\/admin/,
      });

      await openAbcTrackerViaSidebar(adminPage);
      await selectStudentIfNeeded(adminPage, STUDENT_NAME);

      // Admin can see the incident logged by the teacher.
      await expect(adminPage.getByText(antecedentText).first()).toBeVisible({
        timeout: ACTION_TIMEOUT,
      });

      // Admin also has write controls (sanity check for role capability).
      await expect(adminPage.locator("#abc-log-btn")).toBeVisible({ timeout: ACTION_TIMEOUT });

      await adminPage.screenshot({
        path: screenshotPath("abc-admin-view.png"),
        fullPage: true,
      });

      await adminContext.close();
      adminContext = null;
    } finally {
      await teacherContext?.close();
      await parentContext?.close();
      await caregiverContext?.close();
      await adminContext?.close();
    }
  });
});
