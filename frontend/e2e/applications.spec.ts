import { test, expect } from "./support/fixtures";
import { expectPdfAt } from "./support/helpers/api";
import { seed } from "./support/seed-data";

const J = seed.jobs;

// The first three tests change the seeded jobs and do not undo it: every run starts from a fresh seed, and
// playwright.config.ts sets retries to 0 because a retry would find the job already changed.

test.describe("Application tracking", () => {
  test("I applied records the application and lists it under Applications", async ({ page, openJob }) => {
    await openJob(J.apply.title);
    await page.getByRole("button", { name: "I applied" }).click();
    await page.getByRole("button", { name: "Yes, I applied" }).click();
    await expect(page.getByText("Status:").locator("..").getByText("Applied", { exact: true })).toBeVisible();
    await page.goto("/applications");
    await expect(page.getByRole("link", { name: J.apply.title }).first()).toBeVisible();
  });

  test("Discard marks the job discarded", async ({ page, openJob }) => {
    await openJob(J.discard.title);
    await page.getByRole("button", { name: "Discard" }).click();
    await page.getByRole("button", { name: "Yes, discard" }).click();
    await expect(page.getByText("Status:").locator("..").getByText("Discarded", { exact: true })).toBeVisible();
  });

  test("Undo takes a discard back and the job is undecided again", async ({ page, openJob }) => {
    await openJob(J.discard.title);
    await expect(page.getByText("Status:").locator("..").getByText("Discarded", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Undo discard" }).click();
    await expect(page.getByText("Status:").locator("..").getByText("Not applied yet", { exact: true })).toBeVisible();
    await expect(page.getByRole("status").filter({ hasText: "Undone" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Undo discard" })).toHaveCount(0);
  });

    test("a follow-up that is due after 5 days is listed and completing it removes it", async ({ page }) => {
    await page.goto("/applications");
    const due = page.getByRole("listitem").filter({ hasText: J.followup.title }).filter({ hasText: "Day 3 follow-up" });
    await expect(due).toHaveCount(1);
    await due.getByRole("button", { name: "Mark follow-up done" }).click();
    await expect(page.getByRole("listitem").filter({ hasText: J.followup.title }).filter({ hasText: "Day 3 follow-up" })).toHaveCount(0);
  });

  test("Recently applied lists the files used, and they download as PDFs", async ({ page }) => {
    await page.goto("/applications");
    const item = page.getByRole("listitem").filter({ hasText: J.shipped.title }).filter({ has: page.getByRole("link", { name: "Cover letter (PDF)" }) });
    await expect(item).toContainText(J.shipped.company);
    for (const name of ["Tailored resume (PDF)", "Cover letter (PDF)"]) {
      const href = await item.getByRole("link", { name }).getAttribute("href");
      await expectPdfAt(page, href!);
    }
  });
});
