import { test, expect } from "./support/fixtures";

// Only the validation that happens before the model is called, so no Ollama is needed.
// SPEC NFR-05: the form keeps what the user typed after a validation error.
test.describe("Job intake validation", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/jobs");
  });

  test("the extract button stays disabled until there is text", async ({ page }) => {
    const button = page.getByRole("button", { name: "Extract and check" });
    await expect(button).toBeDisabled();
    await page.getByLabel("Posting text").fill("Some posting text");
    await expect(button).toBeEnabled();
  });

  test("text that is too short shows a clear error and keeps what was typed", async ({ page }) => {
    const box = page.getByLabel("Posting text");
    await box.fill("Too short to extract");
    await page.getByRole("button", { name: "Extract and check" }).click();
    await expect(page.getByRole("alert").filter({ hasText: "too short to extract" })).toBeVisible();
    await expect(box).toHaveValue("Too short to extract");
  });

  test("an application URL that is not http(s) is refused and the posting text is kept", async ({ page }) => {
    const posting = "Senior Data Engineer at Acme Ltd in London. Build and run data pipelines.";
    await page.getByLabel("Posting text").fill(posting);
    await page.getByLabel(/Application URL/).fill("ftp://example.com/job");
    await page.getByRole("button", { name: "Extract and check" }).click();
    await expect(page.getByRole("alert").filter({ hasText: "must start with http" })).toBeVisible();
    await expect(page.getByLabel("Posting text")).toHaveValue(posting);
  });
});
