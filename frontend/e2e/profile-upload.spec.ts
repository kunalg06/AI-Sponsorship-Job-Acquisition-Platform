import { test, expect } from "./support/fixtures";

// Upload validation that fails before the model reads anything: the current CV must stay untouched.
test.describe("Profile: CV upload validation", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/profile");
    await expect(page.getByText("No CV yet.")).toBeVisible();
  });

  test("a CV with too little text is refused and no CV is stored", async ({ page, api }) => {
    await page.getByLabel(/Upload your CV/).setInputFiles({ name: "tiny.txt", mimeType: "text/plain", buffer: Buffer.from("Just a few words.") });
    await expect(page.getByRole("alert").filter({ hasText: "too little text" })).toBeVisible();
    await expect(page.getByText("No CV yet.")).toBeVisible();
    expect((await (await api.get("/api/profile")).json()).has_resume).toBe(false);
  });

  test("a PDF is refused with advice on what to upload instead", async ({ page }) => {
    await page.getByLabel(/Upload your CV/).setInputFiles({ name: "cv.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4") });
    await expect(page.getByRole("alert").filter({ hasText: "Upload a Word (.docx) or plain text (.txt) CV" })).toBeVisible();
  });

  test("a text file that is not UTF-8 is refused", async ({ page }) => {
    await page.getByLabel(/Upload your CV/).setInputFiles({ name: "latin1.txt", mimeType: "text/plain", buffer: Buffer.from(Array(300).fill(0xe9)) });
    await expect(page.getByRole("alert").filter({ hasText: "must be UTF-8" })).toBeVisible();
  });
});
