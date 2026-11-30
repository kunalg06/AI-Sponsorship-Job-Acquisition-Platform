import { test, expect } from "./support/fixtures";

test.describe("Jobs list", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/jobs");
    await expect(page.getByRole("table")).toBeVisible();
  });

  test("shows the where-jobs-come-from note and every seeded job", async ({ page }) => {
    await expect(page.getByText("come only from postings you paste")).toBeVisible();
    await expect(page.getByRole("link", { name: "Senior Data Engineer" })).toBeVisible();
    await expect(page.getByText("7 of 7 shown")).toBeVisible();
  });

  test("sorting by Match puts the highest score first and sets aria-sort", async ({ page }) => {
    const matchHeader = page.getByRole("columnheader", { name: /Match/ });
    await matchHeader.getByRole("button").click();
    await expect(matchHeader).toHaveAttribute("aria-sort", "descending");
    // ML Engineer is seeded at 92%, the highest
    await expect(page.locator("tbody tr").first().getByRole("link")).toHaveText("ML Engineer");
    await matchHeader.getByRole("button").click();
    await expect(matchHeader).toHaveAttribute("aria-sort", "ascending");
  });

  test("the filter narrows the table and says how many are shown", async ({ page }) => {
    await page.getByLabel("Filter").fill("delta");
    await expect(page.getByText("1 of 7 shown")).toBeVisible();
    await expect(page.getByRole("link", { name: "Data Scientist" })).toBeVisible();
    await page.getByLabel("Filter").fill("no such company");
    await expect(page.getByText("No jobs match this filter.")).toBeVisible();
  });

  test("needs-review banner and toggle isolate the approximate-match job", async ({ page }) => {
    await expect(page.getByRole("status").filter({ hasText: "1 job needs your review" })).toBeVisible();
    await page.getByLabel("Needs review only").check();
    await expect(page.getByText("1 of 7 shown")).toBeVisible();
    await expect(page.getByRole("link", { name: "Platform Engineer" })).toBeVisible();
  });

  test("expanding a row shows salary, source and the saved posting link", async ({ page }) => {
    await page.getByRole("button", { name: "Show details for Senior Data Engineer" }).click();
    const detail = page.locator("tr[id^='job-detail-']").first();
    await expect(detail.getByText("£75,000")).toBeVisible();
    await expect(detail.getByText("Pasted by you")).toBeVisible();
    const link = detail.getByRole("link", { name: /Open posting/ });
    await expect(link).toHaveAttribute("href", "https://example.com/jobs/1");
    await expect(link).toHaveAttribute("target", "_blank");
    await expect(link).toHaveAttribute("rel", /noopener/);
  });

  test("digest-imported jobs are labelled and a job with no link says so", async ({ page }) => {
    await page.getByRole("button", { name: "Show details for Platform Engineer" }).click();
    await expect(page.locator("tr[id^='job-detail-']").getByText("Digest import")).toBeVisible();
    await page.getByRole("button", { name: "Show details for ML Engineer" }).click();
    await expect(page.getByText("No link saved").first()).toBeVisible();
  });
});
