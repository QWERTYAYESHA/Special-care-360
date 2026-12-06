import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import path from "node:path";

/**
 * Stage 4b - Medication Administration (local emulators, seeded data).
 *
 * Preconditions (see e2e/seed-medication.mjs):
 * - e2e/seed.mjs has been run.
 * - e2e/seed-medication.mjs has been run to add a scheduled medication to
 *   E2E Student One's medicalProfile/main (no existing administration record for today).
 *
 * Flow (real UI, sidebar navigation only after login):
 * 1) Teacher opens Daily Care via sidebar, confirms "not administered" requires a note,
 *    then records the dose as administered.
 * 2) Parent opens Daily Care via sidebar, sees the administered status read-only.
 * 3) Caregiver opens Daily Care via sidebar, confirms they cannot record.
 *
 * Notes:
 * - Medication administration lives on /dashboard/daily-care (MedicationAdministration component).
 * - CSS may capitalize button text; selectors use case-insensitive regex / role names.
 * - Navigate using sidebar links, not direct dashboard URLs.
 * - 20s timeout on every action/wait.
 * - Screenshots saved to docs/screenshots/.
 */

const PASSWORD = "E2e-Pass-123!";
const ACTION_TIMEOUT = 20_000;
const STUDENT_NAME = "E2E Student One";
const MED_NAME = "E2E Test Med";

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

async function openDailyCareViaSidebar(page: Page): Promise<void> {
  // Navigate using sidebar link (not direct URL).
  const dailyCareLink = page.getByRole("link", { name: /daily care/i });
  await expect(dailyCareLink).toBeVisible({ timeout: ACTION_TIMEOUT });
  await dailyCareLink.click({ timeout: ACTION_TIMEOUT });

  await expect(page).toHaveURL(/\/dashboard\/daily-care/, { timeout: ACTION_TIMEOUT });
  await expect(page.getByRole("heading", { name: /daily care journal/i })).toBeVisible({
    timeout: ACTION_TIMEOUT,
  });
}

async function selectStudentIfNeeded(page: Page, studentName: string): Promise<void> {
  const select = page.locator("#dc-student-select");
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
  await expect(page.getByText(studentName).first()).toBeVisible({ timeout: ACTION_TIMEOUT });
}

test.describe("Stage 4b - Medication Administration (local emulators)", () => {
  test.setTimeout(5 * 60 * 1000);

  test("teacher records dose, not-given requires note, parent read-only, caregiver cannot record", async ({
    browser,
  }) => {
    let teacherContext: BrowserContext | null = null;
    let parentContext: BrowserContext | null = null;
    let caregiverContext: BrowserContext | null = null;

    try {
      // ── 1) Teacher: "not administered" requires a note, then record as administered ──
      teacherContext = await browser.newContext();
      const teacherPage = await teacherContext.newPage();

      await loginAs(teacherPage, {
        roleButton: /Teacher Login/i,
        email: "teacher@e2e.test",
        expectedPath: /\/dashboard\/students/,
      });

      await openDailyCareViaSidebar(teacherPage);
      await selectStudentIfNeeded(teacherPage, STUDENT_NAME);

      // Medication Administration section should show the seeded dose.
      const medSection = teacherPage.locator('section[aria-labelledby="medication-administration-heading"]');
      await expect(medSection).toBeVisible({ timeout: ACTION_TIMEOUT });
      await expect(medSection.getByText(MED_NAME).first()).toBeVisible({ timeout: ACTION_TIMEOUT });

      // Locate the dose card/article containing the medication.
      const doseCard = medSection.locator("article", { hasText: MED_NAME }).first();
      await expect(doseCard).toBeVisible({ timeout: ACTION_TIMEOUT });

      // "Not given" requires a note.
      const notGivenButton = doseCard.getByRole("button", { name: /not given/i });
      const recordGivenButton = doseCard.getByRole("button", { name: /record given/i });
      const reasonInput = doseCard.getByRole("textbox", { name: /reason dose was not given/i });

      await expect(notGivenButton).toBeVisible({ timeout: ACTION_TIMEOUT });
      await expect(recordGivenButton).toBeVisible({ timeout: ACTION_TIMEOUT });
      await expect(reasonInput).toBeVisible({ timeout: ACTION_TIMEOUT });

      // Click "Not given" with no note -> error toast.
      await notGivenButton.click({ timeout: ACTION_TIMEOUT });
      await expect(
        teacherPage.getByText(/add a reason before recording a dose that was not given/i).first()
      ).toBeVisible({ timeout: ACTION_TIMEOUT });

      // Now record the dose as administered.
      await recordGivenButton.click({ timeout: ACTION_TIMEOUT });
      await expect(teacherPage.getByText(/dose recorded\./i).first()).toBeVisible({
        timeout: ACTION_TIMEOUT,
      });

      // Status should reflect administered / recorded by.
      await expect(doseCard.getByText(/administered/i).first()).toBeVisible({
        timeout: ACTION_TIMEOUT,
      });
      await expect(doseCard.getByText(/recorded by/i).first()).toBeVisible({
        timeout: ACTION_TIMEOUT,
      });

      // Record controls should no longer be present for an administered dose.
      await expect(doseCard.getByRole("button", { name: /record given/i })).toHaveCount(0);
      await expect(doseCard.getByRole("button", { name: /not given/i })).toHaveCount(0);

      await teacherPage.screenshot({
        path: screenshotPath("medication-teacher-administered.png"),
        fullPage: true,
      });

      await teacherContext.close();
      teacherContext = null;

      // ── 2) Parent sees the status read-only ────────────────────────────────
      parentContext = await browser.newContext();
      const parentPage = await parentContext.newPage();

      await loginAs(parentPage, {
        roleButton: /Parent Login/i,
        email: "parent@e2e.test",
        expectedPath: /\/dashboard\/students/,
      });

      await openDailyCareViaSidebar(parentPage);
      await selectStudentIfNeeded(parentPage, STUDENT_NAME);

      const parentMedSection = parentPage.locator(
        'section[aria-labelledby="medication-administration-heading"]'
      );
      await expect(parentMedSection).toBeVisible({ timeout: ACTION_TIMEOUT });
      const parentDoseCard = parentMedSection.locator("article", { hasText: MED_NAME }).first();
      await expect(parentDoseCard).toBeVisible({ timeout: ACTION_TIMEOUT });

      // Read-only: can see status, cannot record.
      await expect(parentDoseCard.getByText(/administered/i).first()).toBeVisible({
        timeout: ACTION_TIMEOUT,
      });
      await expect(parentDoseCard.getByRole("button", { name: /record given/i })).toHaveCount(0);
      await expect(parentDoseCard.getByRole("button", { name: /not given/i })).toHaveCount(0);
      await expect(
        parentDoseCard.getByRole("textbox", { name: /reason dose was not given/i })
      ).toHaveCount(0);

      await parentPage.screenshot({
        path: screenshotPath("medication-parent-readonly.png"),
        fullPage: true,
      });

      await parentContext.close();
      parentContext = null;

      // ── 3) Caregiver cannot record ─────────────────────────────────────────
      caregiverContext = await browser.newContext();
      const caregiverPage = await caregiverContext.newPage();

      await loginAs(caregiverPage, {
        roleButton: /Caregiver Login/i,
        email: "caregiver@e2e.test",
        expectedPath: /\/dashboard\/students/,
      });

      await openDailyCareViaSidebar(caregiverPage);
      await selectStudentIfNeeded(caregiverPage, STUDENT_NAME);

      const caregiverMedSection = caregiverPage.locator(
        'section[aria-labelledby="medication-administration-heading"]'
      );
      await expect(caregiverMedSection).toBeVisible({ timeout: ACTION_TIMEOUT });
      const caregiverDoseCard = caregiverMedSection.locator("article", { hasText: MED_NAME }).first();
      await expect(caregiverDoseCard).toBeVisible({ timeout: ACTION_TIMEOUT });

      // Caregiver cannot record (no buttons, no reason input).
      await expect(caregiverDoseCard.getByRole("button", { name: /record given/i })).toHaveCount(0);
      await expect(caregiverDoseCard.getByRole("button", { name: /not given/i })).toHaveCount(0);
      await expect(
        caregiverDoseCard.getByRole("textbox", { name: /reason dose was not given/i })
      ).toHaveCount(0);

      // Status remains visible (read-only).
      await expect(caregiverDoseCard.getByText(/administered/i).first()).toBeVisible({
        timeout: ACTION_TIMEOUT,
      });

      await caregiverPage.screenshot({
        path: screenshotPath("medication-caregiver-readonly.png"),
        fullPage: true,
      });

      await caregiverContext.close();
      caregiverContext = null;
    } finally {
      await teacherContext?.close();
      await parentContext?.close();
      await caregiverContext?.close();
    }
  });
});
