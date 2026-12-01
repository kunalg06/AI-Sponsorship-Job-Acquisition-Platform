import { test, expect } from "./support/fixtures";
import { jobCount, seed } from "./support/seed-data";

const J = seed.jobs;
const ALL = `${jobCount} of ${jobCount} shown`;
const ONE = `1 of ${jobCount} shown`;

test.describe("Jobs list", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/jobs");
    await expect(page.getByRole("table")).toBeVisible();
  });

  test("shows the where-jobs-come-from note and every seeded job", async ({ page }) => {
    await expect(page.getByText("come only from postings you paste")).toBeVisible();
    await expect(page.getByRole("link", { name: J.senior.title, exact: true })).toBeVisible();
    await expect(page.getByText(ALL)).toBeVisible();
  });

  test("sorting by Match puts the highest score first and sets aria-sort", async ({ page }) => {
    const matchHeader = page.getByRole("columnheader", { name: /Match/ });
    await matchHeader.getByRole("button").click();
    await expect(matchHeader).toHaveAttribute("aria-sort", "descending");
    // the seeded job with the highest score comes first
    const top = Object.values(J).reduce((a, b) => ((b.score ?? -1) > (a.score ?? -1) ? b : a));
    await expect(page.locator("tbody tr").first().getByRole("link").first()).toHaveText(top.title);
    await matchHeader.getByRole("button").click();
    await expect(matchHeader).toHaveAttribute("aria-sort", "ascending");
  });

  test("in a narrow window the jobs stack instead of scrolling sideways, and Sort by replaces the headers", async ({ page }) => {
    await page.setViewportSize({ width: 600, height: 900 });
    await page.goto("/jobs");
    await expect(page.getByRole("link", { name: J.senior.title, exact: true })).toBeVisible();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow).toBe(0);
    await expect(page.getByRole("columnheader", { name: /Match/ })).toBeHidden();
    await page.getByLabel("Sort by").selectOption("match:desc");
    const top = Object.values(J).reduce((a, b) => ((b.score ?? -1) > (a.score ?? -1) ? b : a));
    await expect(page.locator("tbody tr").first().getByRole("link").first()).toHaveText(top.title);
  });

  test("every Open link names its job, and the table caption matches the layout in use", async ({ page }) => {
    const names = await page.locator("tbody tr a[href^='/jobs/']").evaluateAll((as) => as.map((a) => a.getAttribute("aria-label")).filter(Boolean));
    expect(names.length).toBeGreaterThan(1);
    expect(new Set(names).size).toBe(names.length);
    expect(names).toContain(`Open ${J.senior.title}`);
    // wide: sortable columns; narrow: the caption points at the Sort by control instead (the other span is display:none)
    const wide = page.locator("caption span", { hasText: "sortable by column" });
    const narrow = page.locator("caption span", { hasText: "Sort by control" });
    await expect(wide).toBeVisible();
    await expect(narrow).toBeHidden();
    await page.setViewportSize({ width: 600, height: 900 });
    await expect(narrow).toBeVisible();
    await expect(wide).toBeHidden();
  });

  test("in the stacked layout each cell announces its column, and at full width the header does that instead", async ({ page }) => {
    const row = page.locator("tbody tr").first();
    const label = (name: string) => row.locator("span.sr-only", { hasText: `${name}:` });
    await expect(label("Match")).toBeHidden(); // wide: the column header names it
    await page.setViewportSize({ width: 600, height: 900 });
    for (const name of ["Sponsor", "Match", "Stage", "Added"]) await expect(label(name)).toBeAttached();
    for (const name of ["Sponsor", "Match", "Stage", "Added"]) await expect(label(name)).toBeVisible(); // sr-only is clipped, not display:none
  });

  test("the filter narrows the table and says how many are shown", async ({ page }) => {
    await page.getByLabel("Filter").fill(J.docs.company.split(" ")[0]);
    await expect(page.getByText(ONE)).toBeVisible();
    await expect(page.getByRole("link", { name: J.docs.title, exact: true })).toBeVisible();
    await page.getByLabel("Filter").fill("no such company");
    await expect(page.getByText("No jobs match this filter.")).toBeVisible();
  });

  test("needs-review banner and toggle isolate the approximate-match job", async ({ page }) => {
    await expect(page.getByRole("status").filter({ hasText: "1 job needs your review" })).toBeVisible();
    await page.getByLabel("Needs review only").check();
    await expect(page.getByText(ONE)).toBeVisible();
    await expect(page.getByRole("link", { name: J.platform.title, exact: true })).toBeVisible();
  });

  test("expanding a row shows salary, source and the saved posting link", async ({ page }) => {
    await page.getByRole("button", { name: `Show details for ${J.senior.title}` }).click();
    const detail = page.locator("tr[id^='job-detail-']");
    await expect(detail.getByText(J.senior.salary)).toBeVisible();
    await expect(detail.getByText("Pasted by you")).toBeVisible();
    const link = detail.getByRole("link", { name: /Open posting/ });
    await expect(link).toHaveAttribute("href", J.senior.url);
    await expect(link).toHaveAttribute("target", "_blank");
    await expect(link).toHaveAttribute("rel", /noopener/);
  });

  test("digest-imported jobs are labelled and a job with no link says so", async ({ page }) => {
    await page.getByRole("button", { name: `Show details for ${J.platform.title}` }).click();
    await expect(page.locator("tr[id^='job-detail-']").getByText("Digest import")).toBeVisible();
    await page.getByRole("button", { name: `Show details for ${J.ml.title}` }).click();
    await expect(page.getByText("No link saved")).toBeVisible();
  });
});
