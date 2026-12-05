import { expect, test, type Page } from "@playwright/test";
import { mkdir } from "node:fs/promises";
import path from "node:path";

// Synthetic credentials seeded by e2e/seed.mjs into the local Firebase emulators.
// Do not use against a real project.
const PASSWORD = "E2e-Pass-123!";

const ROLES = [
  {
    key: "admin",
    email: "admin@e2e.test",
    roleButtonName: /Admin Login/i,
    expectedPath: /\/dashboard\/admin/,
    landmark: async (page: Page) => {
      await expect(page.getByRole("heading", { name: "Admin Panel" }).first()).toBeVisible();
    },
  },
  {
    key: "teacher",
    email: "teacher@e2e.test",
    roleButtonName: /Teacher Login/i,
    expectedPath: /\/dashboard\/students/,
    landmark: async (page: Page) => {
      // Seed links teacher to s1; the students page auto-selects the first student.
      await expect(page.getByText("E2E Student One").first()).toBeVisible();
    },
  },
  {
    key: "therapist",
    email: "therapist@e2e.test",
    roleButtonName: /Therapist Login/i,
    expectedPath: /\/dashboard\/students/,
    landmark: async (page: Page) => {
      await expect(page.getByText("E2E Student One").first()).toBeVisible();
    },
  },
  {
    key: "parent",
    email: "parent@e2e.test",
    roleButtonName: /Parent Login/i,
    expectedPath: /\/dashboard\/students/,
    landmark: async (page: Page) => {
      await expect(page.getByText("E2E Student One").first()).toBeVisible();
    },
  },
  {
    key: "caregiver",
    email: "caregiver@e2e.test",
    roleButtonName: /Caregiver Login/i,
    expectedPath: /\/dashboard\/students/,
    landmark: async (page: Page) => {
      await expect(page.getByText("E2E Student One").first()).toBeVisible();
    },
  },
] as const;

test.describe("Stage 4a - login (all roles)", () => {
  test.beforeAll(async () => {
    await mkdir(path.join(process.cwd(), "screenshots"), { recursive: true });
  });

  for (const role of ROLES) {
    test(`${role.key} can sign in and reach dashboard`, async ({ page }) => {
      // 1) Open login page.
      await page.goto("/");
      await expect(
        page.getByRole("heading", { name: "Special Care 360" })
      ).toBeVisible();

      // 2) Select role (real selector: role button rendered from ROLES in app/page.tsx).
      await page.getByRole("button", { name: role.roleButtonName }).click();

      // 3) Fill credentials (real selectors: #login-email, #login-password from app/page.tsx).
      await page.locator("#login-email").fill(role.email);
      await page.locator("#login-password").fill(PASSWORD);

      // 4) Submit (real selector: #login-submit).
      await page.locator("#login-submit").click();

      // 5) Confirm navigation + role-appropriate dashboard landmark.
      await expect(page).toHaveURL(role.expectedPath, { timeout: 30_000 });
      await role.landmark(page);

      // 6) Screenshot evidence (explicit, not only-on-failure).
      await page.screenshot({
        path: path.join(process.cwd(), "screenshots", `login-${role.key}.png`),
        fullPage: true,
      });
    });
  }
});

