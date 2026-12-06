import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import path from "node:path";

/**
 * Stage 4b - Daily Care Journal (local emulators, seeded data).
 *
 * Flow (real UI, sidebar navigation only after login):
 * 1) Teacher logs in, opens Daily Care via sidebar, creates/saves a journal entry for E2E Student One.
 * 2) Parent logs in, opens Daily Care via sidebar, sees the entry in the digest (read-only).
 * 3) Caregiver logs in, opens Daily Care via sidebar, confirms they cannot write (no journal form/save).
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
  const select = page.locator("#student-select");
  if (await select.isVisible().catch(() => false)) {
    // Select by label (student name). Fallback: pick option containing the name.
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
  // Confirm the student is shown/selected somewhere on the page.
  await expect(page.getByText(studentName).first()).toBeVisible({ timeout: ACTION_TIMEOUT });
}

test.describe("Stage 4b - Daily Care Journal (local emulators)", () => {
  test.setTimeout(5 * 60 * 1000);

  test("teacher creates journal, parent sees digest read-only, caregiver cannot write", async ({
    browser,
  }) => {
    const noteText = `E2E journal note ${Date.now()}`;

    let teacherContext: BrowserContext | null = null;
    let parentContext: BrowserContext | null = null;
    let caregiverContext: BrowserContext | null = null;

    try {
      // ── 1) Teacher creates/saves an entry ──────────────────────────────────
      teacherContext = await browser.newContext();
      const teacherPage = await teacherContext.newPage();

      await loginAs(teacherPage, {
        roleButton: /Teacher Login/i,
        email: "teacher@e2e.test",
        expectedPath: /\/dashboard\/students/,
      });

      await openDailyCareViaSidebar(teacherPage);
      await selectStudentIfNeeded(teacherPage, STUDENT_NAME);

      // Teacher should see the journal form (not guardian/read-only). Ensure form is visible.
      // If "View Digest" is showing, we're in form mode already (button toggles to digest).
      const fillJournalToggle = teacherPage.getByRole("button", { name: /fill journal/i });
      if (await fillJournalToggle.isVisible().catch(() => false)) {
        // Currently in digest mode; switch to fill journal mode.
        await fillJournalToggle.click({ timeout: ACTION_TIMEOUT });
      }

      await expect(teacherPage.getByRole("heading", { name: /daily care journal/i })).toBeVisible({
        timeout: ACTION_TIMEOUT,
      });
      await expect(teacherPage.locator("#journal-notes")).toBeVisible({ timeout: ACTION_TIMEOUT });

      // Fill a recognizable note. (Other fields have defaults; this is enough to identify the entry.)
      await teacherPage.locator("#journal-notes").fill(noteText, { timeout: ACTION_TIMEOUT });

      // Optional: mark a mood (Morning -> Happy) if visible; keeps entry realistic but non-essential.
      const morningHappy = teacherPage.locator('button[title="Happy"]').first();
      if (await morningHappy.isVisible().catch(() => false)) {
        await morningHappy.click({ timeout: ACTION_TIMEOUT });
      }

      // Save (button text is "Save Journal" or "Update Journal"; CSS may capitalize).
      const saveButton = teacherPage.getByRole("button", { name: /save journal|update journal/i });
      await expect(saveButton).toBeVisible({ timeout: ACTION_TIMEOUT });
      await expect(saveButton).toBeEnabled({ timeout: ACTION_TIMEOUT });
      await saveButton.click({ timeout: ACTION_TIMEOUT });

      // Confirmation: toast "Journal saved!" or "Journal updated!" appears.
      await expect(teacherPage.getByText(/journal saved!|journal updated!/i).first()).toBeVisible({
        timeout: ACTION_TIMEOUT,
      });

      await teacherPage.screenshot({
        path: screenshotPath("journal-teacher-saved.png"),
        fullPage: true,
      });

      await teacherContext.close();
      teacherContext = null;

      // ── 2) Parent sees the entry read-only in the digest ───────────────────
      parentContext = await browser.newContext();
      const parentPage = await parentContext.newPage();

      await loginAs(parentPage, {
        roleButton: /Parent Login/i,
        email: "parent@e2e.test",
        expectedPath: /\/dashboard\/students/,
      });

      await openDailyCareViaSidebar(parentPage);
      await selectStudentIfNeeded(parentPage, STUDENT_NAME);

      // Parent is guardian/read-only; digest should be shown by default.
      // If somehow in form mode (should not happen), switch to digest.
      const viewDigestToggle = parentPage.getByRole("button", { name: /view digest/i });
      if (await viewDigestToggle.isVisible().catch(() => false)) {
        await viewDigestToggle.click({ timeout: ACTION_TIMEOUT });
      }

      // Digest view should render the saved note as text (read-only).
      await expect(parentPage.getByText(noteText).first()).toBeVisible({ timeout: ACTION_TIMEOUT });

      // Read-only assertions: no Save/Update Journal button and no editable journal notes textarea.
      await expect(parentPage.getByRole("button", { name: /save journal|update journal/i })).toHaveCount(0);
      await expect(parentPage.locator("#journal-notes")).toHaveCount(0);

      // Digest heading/content should be present.
      await expect(parentPage.getByText(/daily journal/i).first()).toBeVisible({
        timeout: ACTION_TIMEOUT,
      });

      await parentPage.screenshot({
        path: screenshotPath("journal-parent-digest.png"),
        fullPage: true,
      });

      await parentContext.close();
      parentContext = null;

      // ── 3) Caregiver cannot write (read-only / no journal form) ────────────
      caregiverContext = await browser.newContext();
      const caregiverPage = await caregiverContext.newPage();

      await loginAs(caregiverPage, {
        roleButton: /Caregiver Login/i,
        email: "caregiver@e2e.test",
        expectedPath: /\/dashboard\/students/,
      });

      await openDailyCareViaSidebar(caregiverPage);
      await selectStudentIfNeeded(caregiverPage, STUDENT_NAME);

      // Caregiver is guardian and cannot edit. The journal form must not be available.
      await expect(caregiverPage.getByRole("button", { name: /save journal|update journal/i })).toHaveCount(0);
      await expect(caregiverPage.locator("#journal-notes")).toHaveCount(0);
      await expect(caregiverPage.getByRole("button", { name: /fill journal/i })).toHaveCount(0);

      // Caregiver should still be able to see the digest/read-only content.
      // (The note may be visible if digest is shown; assert no write controls either way.)
      await expect(caregiverPage.getByRole("heading", { name: /daily care journal/i })).toBeVisible({
        timeout: ACTION_TIMEOUT,
      });

      // If digest rendered, the saved note should be visible read-only.
      const noteVisible = await caregiverPage.getByText(noteText).first().isVisible().catch(() => false);
      if (!noteVisible) {
        // If not visible, still capture state; test below asserts the key "cannot write" constraints.
        // Do not fail here on visibility alone — the primary assertion is no-write.
      } else {
        await expect(caregiverPage.getByText(noteText).first()).toBeVisible({ timeout: ACTION_TIMEOUT });
      }

      await caregiverPage.screenshot({
        path: screenshotPath("journal-caregiver-readonly.png"),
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

