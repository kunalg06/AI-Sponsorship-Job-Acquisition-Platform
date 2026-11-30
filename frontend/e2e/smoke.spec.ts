import { test, expect } from "./support/fixtures";

test.describe("App shell", () => {
  test("dashboard shows backend health and every nav section", async ({ page }) => {
    // Given the app is running against the seeded test data
    await page.goto("/");
    // Then the dashboard heading, tab title and databases are visible
    await expect(page.getByRole("heading", { level: 1, name: "Dashboard" })).toBeVisible();
    await expect(page).toHaveTitle(/Dashboard - Sponsorship Jobs/);
    await expect(page.getByText("jobs.db")).toBeVisible();
    // And the main navigation reaches each section
    const nav = page.getByRole("navigation", { name: "Main" });
    for (const name of ["Dashboard", "Jobs", "Profile", "Applications", "Roadmap", "Settings"]) {
      await expect(nav.getByRole("link", { name })).toBeVisible();
    }
  });

  test("each page sets its own tab title", async ({ page }) => {
    for (const [path, title] of [["/jobs", "Jobs"], ["/profile", "Profile"], ["/applications", "Applications"]] as const) {
      await page.goto(path);
      await expect(page).toHaveTitle(new RegExp(`${title} - Sponsorship Jobs`));
    }
  });
});
