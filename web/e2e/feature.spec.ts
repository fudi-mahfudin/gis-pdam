import { expect, test } from "@playwright/test";
import {
  findDrawn,
  isPrimaryRed,
  KARAWACI,
  primaryPipeShare,
  signIn,
  stubBasemaps,
} from "./support";

test.beforeEach(async ({ page }) => {
  await stubBasemaps(page);
  await signIn(page, "viewer");
});

test("a Viewer clicks a Pipe and sees its attributes and derived values, all read-only", async ({
  page,
}) => {
  test.skip(!KARAWACI, "needs the Karawaci dataset (run `just fetch-data`)");
  await expect.poll(() => primaryPipeShare(page)).toBeGreaterThan(0.001);
  const onPipe = await findDrawn(page, isPrimaryRed);
  expect(onPipe).not.toBeNull();

  await page.getByTestId("map").click({ position: onPipe ?? { x: 0, y: 0 } });

  await expect(page.getByTestId("feature-title")).toHaveText(/PIP-\d{6}/);
  const form = page.locator(".feature-form");
  await expect(form.getByLabel("Pipe Class")).toHaveValue("Distribution");
  await expect(form.getByLabel("Distribution Order")).toHaveValue("Primary");
  await expect(form.getByLabel("Length")).toHaveValue(/^\d+\.\d m$/);
  await expect(form.getByLabel("Start Node")).toHaveValue(/^[A-Z]{3}-\d{6}$/);
  await expect(form.getByLabel("End Node")).toHaveValue(/^[A-Z]{3}-\d{6}$/);
  await expect(form.getByLabel("Customers on the Pipe")).toHaveValue(/^\d+$/);
  const fields = form.locator("input, select, textarea");
  expect(await fields.count()).toBeGreaterThan(10);
  for (const field of await fields.all()) {
    await expect(field).not.toBeEditable();
  }

  await page.getByText("History", { exact: true }).click();
  await expect(page.getByRole("list", { name: "History" })).toContainText(
    "Loaded from karawaci.gpkg on",
  );
});
