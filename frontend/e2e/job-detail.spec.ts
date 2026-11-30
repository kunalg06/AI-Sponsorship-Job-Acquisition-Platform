import { test, expect } from "./support/fixtures";

test.describe("Job page", () => {
  test("summary strip, salary and a safe posting link", async ({ page, openJob }) => {
    await openJob("Senior Data Engineer");
    const summary = page.getByRole("list", { name: "Summary" });
    await expect(summary.getByText("82% match")).toBeVisible();
    await expect(summary.getByText("Register match")).toBeVisible();
    await expect(summary.getByText("£75,000")).toBeVisible();
    await expect(page.getByRole("link", { name: /Open original posting/ })).toHaveAttribute("rel", /noopener/);
  });

  test("salary left blank in the posting is shown as not stated, never invented", async ({ page, openJob }) => {
    await openJob("ML Engineer");
    await expect(page.getByRole("list", { name: "Summary" }).getByText("Salary not stated")).toBeVisible();
    await expect(page.getByText("No link saved")).toBeVisible();
  });

  test("an approximate sponsor match is called out as needing review", async ({ page, openJob }) => {
    await openJob("Platform Engineer");
    await expect(page.getByRole("status").filter({ hasText: "Needs your review" })).toBeVisible();
  });

  test("a job still being scored shows the scoring state, not a missing-profile warning", async ({ page, openJob }) => {
    await openJob("Backend Developer");
    await expect(page.getByText("Scoring this job against your profile").first()).toBeVisible();
    await expect(page.getByText("no profile, no description")).toHaveCount(0);
  });

  test("sponsorship override can be set with a note and cleared again", async ({ page, openJob }) => {
    await openJob("ML Engineer");
    await expect(page.getByText("Not on register").first()).toBeVisible();
    await page.getByLabel(/Note \(optional/).fill("Confirmed by HR email");
    await page.getByRole("button", { name: "I confirmed this employer sponsors" }).click();
    await expect(page.getByText("You confirmed sponsorship").first()).toBeVisible();
    await expect(page.getByText(/Your note: Confirmed by HR email/)).toBeVisible();
    await page.getByRole("button", { name: "Clear my override" }).click();
    await expect(page.getByText("Not on register").first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Clear my override" })).toHaveCount(0);
  });

  test("generated PDFs are listed and download as PDF files", async ({ page, openJob }) => {
    await openJob("Data Scientist");
    const row = page.getByRole("row", { name: /Tailored resume \(PDF, ATS-ready\)/ });
    await expect(row).toBeVisible();
    const href = await row.getByRole("link", { name: /Download/ }).getAttribute("href");
    const res = await page.request.get(href!);
    expect(res.status()).toBe(200);
    expect(res.headers()["content-type"]).toBe("application/pdf");
    expect((await res.body()).subarray(0, 4).toString()).toBe("%PDF");
  });
});
