import { test, expect } from "./support/fixtures";

test.describe("Application tracking", () => {
  test("I applied records the application and lists it under Applications", async ({ page, openJob }) => {
    await openJob("Applied Test Role");
    await page.getByRole("button", { name: "I applied" }).click();
    await expect(page.getByText("Status:").locator("..").getByText("applied", { exact: true })).toBeVisible();
    await page.goto("/applications");
    await expect(page.getByRole("link", { name: "Applied Test Role" }).first()).toBeVisible();
  });

  test("Discard marks the job discarded", async ({ page, openJob }) => {
    await openJob("Discard Test Role");
    await page.getByRole("button", { name: "Discard" }).click();
    await expect(page.getByText("Status:").locator("..").getByText("discarded", { exact: true })).toBeVisible();
  });
});
