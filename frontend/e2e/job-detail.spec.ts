import { test, expect } from "./support/fixtures";
import { expectPdfAt } from "./support/helpers/api";
import { matchText, seed } from "./support/seed-data";

const J = seed.jobs;

test.describe("Job page", () => {
  test("summary strip, salary and a safe posting link", async ({ page, openJob }) => {
    await openJob(J.senior.title);
    const summary = page.getByRole("list", { name: "Summary" });
    await expect(summary.getByText(matchText(J.senior.score))).toBeVisible();
    await expect(summary.getByText("Register match")).toBeVisible();
    await expect(summary.getByText(J.senior.salary)).toBeVisible();
    await expect(page.getByRole("link", { name: /Open original posting/ })).toHaveAttribute("rel", /noopener/);
  });

  test("salary left blank in the posting is shown as not stated, never invented", async ({ page, openJob }) => {
    await openJob(J.ml.title);
    await expect(page.getByRole("list", { name: "Summary" }).getByText("Salary not stated")).toBeVisible();
    await expect(page.getByText("No link saved")).toBeVisible();
  });

  test("an approximate sponsor match is called out as needing review", async ({ page, openJob }) => {
    await openJob(J.platform.title);
    await expect(page.getByRole("status").filter({ hasText: "Needs your review" })).toBeVisible();
  });

  test("the sponsorship override sits inside the needs-review callout, next to its reason", async ({ page, openJob }) => {
    await openJob(J.platform.title);
    const callout = page.getByRole("status").filter({ hasText: "Needs your review" });
    await expect(callout.getByRole("button", { name: "I confirmed this employer sponsors" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Sponsorship override" })).toHaveCount(0); // no separate card while the callout is up
  });

  test("an applied job leads with its Application card, before Documents", async ({ page, openJob }) => {
    await openJob(J.shipped.title);
    const headings = await page.getByRole("heading", { level: 2 }).allTextContents();
    expect(headings.indexOf("Application")).toBeGreaterThan(-1);
    expect(headings.indexOf("Application")).toBeLessThan(headings.indexOf("Documents"));
  });

  test("a job still being scored shows the scoring state, not a missing-profile warning", async ({ page, openJob }) => {
    await openJob(J.scoring.title);
    await expect(page.getByText("Scoring this job against your profile").first()).toBeVisible();
    await expect(page.getByText("no profile, no description")).toHaveCount(0);
  });

  test("sponsorship override can be set with a note and cleared again", async ({ page, openJob }) => {
    await openJob(J.ml.title);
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
    await openJob(J.docs.title);
    const row = page.getByRole("row", { name: /Tailored resume \(PDF, ATS-ready\)/ });
    await expect(row).toBeVisible();
    const href = await row.getByRole("link", { name: /Download/ }).getAttribute("href");
    await expectPdfAt(page, href!);
  });
});
