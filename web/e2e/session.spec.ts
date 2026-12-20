import { expect, test } from "@playwright/test";
import { signIn, stubBasemaps } from "./support";

test.beforeEach(async ({ page }) => {
  await stubBasemaps(page);
});

test("with no session the site shows the login page", async ({ page }) => {
  await page.goto("/");

  await expect(page.getByRole("form", { name: "Sign in" })).toBeVisible();
});

test("a wrong password is refused", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Username").fill("viewer");
  await page.getByLabel("Password").fill("not-the-password");
  await page.getByRole("button", { name: "Sign in" }).click();

  await expect(page.getByRole("alert")).toHaveText("Wrong username or password.");
});

test("after 5 failed sign-ins the next one is locked out", async ({ page }) => {
  // A username of its own, so the lock does not affect the other tests.
  await page.goto("/");
  await page.getByLabel("Username").fill("lockout-probe");
  for (let attempt = 1; attempt <= 6; attempt++) {
    await page.getByLabel("Password").fill(`wrong-password-${String(attempt)}`);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByRole("alert")).toBeVisible();
  }

  await expect(page.getByRole("alert")).toHaveText(
    "Too many failed sign-ins. Try again in 15 minutes.",
  );
});

test("an Admin signs in, sees their role, and signs out", async ({ page }) => {
  await signIn(page, "admin");
  await expect(page.getByTestId("current-user")).toHaveText("admin · Admin");

  await page.getByRole("button", { name: "Sign out" }).click();

  await expect(page.getByRole("form", { name: "Sign in" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("form", { name: "Sign in" })).toBeVisible();
});
