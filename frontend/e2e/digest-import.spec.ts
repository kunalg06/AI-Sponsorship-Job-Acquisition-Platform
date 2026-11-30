import { test, expect } from "./support/fixtures";

// Runs in its own Playwright project AFTER the main one (see playwright.config.ts): importing adds jobs,
// which would change the totals other specs assert on. The model is not involved: digest rows carry
// structured columns, so extraction is skipped.
const CSV = [
  "Match %,Company,Role Title,Location,Sponsor Status,Salary,Job URL,Notes",
  "78%,Zephyr Data Ltd,Analytics Engineer,Reading UK,Licensed,£65000,https://example.com/zephyr,Imported note",
  "66%,Quartz Systems Ltd,Backend Engineer,Slough UK,,,,",
  "50%,,No Company Role,Leeds UK,,,,",
  '90%,Acme Widgets Limited,Senior Data Engineer,"London, UK",Licensed,,https://example.com/jobs/1,',
].join("\n");

test.describe("Digest import", () => {
  test("imports valid rows, reports the blank row and the duplicate, and keeps the sheet's values separate", async ({ page }) => {
    await page.goto("/jobs");
    await page.getByLabel("Digest file").setInputFiles({ name: "digest.csv", mimeType: "text/csv", buffer: Buffer.from(CSV) });

    const report = page.getByRole("status").filter({ hasText: "imported" });
    await expect(report).toContainText("2 imported, 1 duplicates skipped, 1 rows skipped, of 4 read.");
    await expect(report).toContainText("Row 4: Company or Role Title is blank.");

    // The imported jobs are in the list, labelled as digest imports, with the sheet's own score kept apart
    await page.getByLabel("Filter").fill("Analytics Engineer");
    await page.getByRole("button", { name: "Show details for Analytics Engineer" }).click();
    const detail = page.locator("tr[id^='job-detail-']");
    await expect(detail.getByText("Digest import")).toBeVisible();
    await expect(detail.getByText("78% (kept separate)")).toBeVisible();
    await expect(detail.getByRole("link", { name: /Open posting/ })).toHaveAttribute("href", "https://example.com/zephyr");
  });

  // Self-contained: it imports the file itself first, so it passes alone, in any order, and after test 1.
  test("importing the same file again creates nothing new", async ({ page, api }) => {
    const file = { name: "digest.csv", mimeType: "text/csv", buffer: Buffer.from(CSV) };
    await page.goto("/jobs");
    await page.getByLabel("Digest file").setInputFiles(file);
    const report = page.getByRole("status").filter({ hasText: "imported" });
    await expect(report).toContainText("of 4 read");
    const before = (await (await api.get("/api/jobs?limit=500")).json()).length;

    await page.getByLabel("Digest file").setInputFiles(file);
    await expect(report).toContainText("0 imported, 3 duplicates skipped, 1 rows skipped");
    expect((await (await api.get("/api/jobs?limit=500")).json()).length).toBe(before);
  });

  test("a file with no Company column is rejected with a clear message and imports nothing", async ({ page, api }) => {
    const before = (await (await api.get("/api/jobs?limit=500")).json()).length;
    await page.goto("/jobs");
    await page.getByLabel("Digest file").setInputFiles({ name: "bad.csv", mimeType: "text/csv", buffer: Buffer.from("Role Title,Location\nEngineer,Leeds\n") });
    await expect(page.getByRole("alert").filter({ hasText: "Missing required column" })).toBeVisible();
    expect((await (await api.get("/api/jobs?limit=500")).json()).length).toBe(before);
  });
});
