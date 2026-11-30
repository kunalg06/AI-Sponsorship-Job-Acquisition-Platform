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

  test("a follow-up that is due after 5 days is listed and completing it removes it", async ({ page }) => {
    await page.goto("/applications");
    const due = page.getByRole("listitem").filter({ hasText: "Followup Test Role" }).filter({ hasText: "Day 3 follow-up" });
    await expect(due).toHaveCount(1);
    await due.getByRole("button", { name: "Mark follow-up done" }).click();
    await expect(page.getByRole("listitem").filter({ hasText: "Followup Test Role" }).filter({ hasText: "Day 3 follow-up" })).toHaveCount(0);
  });

  test("Recently applied lists the files used, and they download as PDFs", async ({ page }) => {
    await page.goto("/applications");
    const item = page.getByRole("listitem").filter({ hasText: "Shipped Role" }).first();
    await expect(item).toContainText("Hotel Systems Ltd");
    for (const name of ["Tailored resume (PDF)", "Cover letter (PDF)"]) {
      const href = await item.getByRole("link", { name }).getAttribute("href");
      const res = await page.request.get(href!);
      expect(res.status()).toBe(200);
      expect(res.headers()["content-type"]).toBe("application/pdf");
    }
  });
});
