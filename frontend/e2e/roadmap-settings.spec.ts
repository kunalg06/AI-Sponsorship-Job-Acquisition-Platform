import { test, expect } from "./support/fixtures";

test.describe("Roadmap", () => {
  test("shows the goal and milestones, and a status change survives a reload", async ({ page }) => {
    await page.goto("/roadmap");
    await expect(page.getByText("Secure a UK sponsorship role (target 2027-03-31)")).toBeVisible();
    await expect(page.getByText("0 of 3 milestones done")).toBeVisible();

    const status = page.getByLabel("Status for Finish DSA fundamentals");
    await status.selectOption("done");
    await expect(page.getByText("1 of 3 milestones done")).toBeVisible();

    await page.reload();
    await expect(page.getByLabel("Status for Finish DSA fundamentals")).toHaveValue("done");

    // restore, so the test can be rerun against the same data
    await page.getByLabel("Status for Finish DSA fundamentals").selectOption("pending");
    await expect(page.getByText("0 of 3 milestones done")).toBeVisible();
  });
});

test.describe("Settings", () => {
  test("lists all four databases (read-only) and the local model card", async ({ page }) => {
    await page.goto("/settings");
    for (const db of ["sponsors", "jobs", "profile", "roadmap"]) {
      await expect(page.getByText(`${db}.db`).first()).toBeVisible();
    }
    // Ollama may or may not be running when the suite is run; the card must be there either way
    await expect(page.getByRole("heading", { name: "Local model (Ollama)" })).toBeVisible();
    await expect(page.getByRole("textbox")).toHaveCount(0); // read-only: nothing to edit
  });
});
