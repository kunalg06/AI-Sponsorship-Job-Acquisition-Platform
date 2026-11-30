import { test, expect } from "./support/fixtures";
import { seed } from "./support/seed-data";

// SPEC NFR-05: everything must be operable from the keyboard, with visible focus.
test.describe("Keyboard operation", () => {
  test("the first Tab stop is the skip link, and it jumps to the main content", async ({ page }) => {
    await page.goto("/jobs");
    await page.keyboard.press("Tab");
    const skip = page.getByRole("link", { name: "Skip to content" });
    await expect(skip).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/#main$/);
  });

  test("a sortable column header sorts when activated with Enter", async ({ page }) => {
    await page.goto("/jobs");
    const header = page.getByRole("columnheader", { name: /Role/ });
    await header.getByRole("button").focus();
    await page.keyboard.press("Enter");
    await expect(header).toHaveAttribute("aria-sort", "ascending");
    await page.keyboard.press("Enter");
    await expect(header).toHaveAttribute("aria-sort", "descending");
  });

  test("a row's details open and close from the keyboard and report their state", async ({ page }) => {
    await page.goto("/jobs");
    const toggle = page.getByRole("button", { name: new RegExp(`details for ${seed.jobs.senior.title}`) });
    await toggle.focus();
    await expect(toggle).toHaveAttribute("aria-expanded", "false");
    await page.keyboard.press("Enter");
    await expect(toggle).toHaveAttribute("aria-expanded", "true");
    await page.keyboard.press("Space");
    await expect(toggle).toHaveAttribute("aria-expanded", "false");
  });

  test("the main navigation marks the current page", async ({ page }) => {
    await page.goto("/applications");
    await expect(page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Applications" })).toHaveAttribute("aria-current", "page");
  });
});
