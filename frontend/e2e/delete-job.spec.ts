import type { APIRequestContext } from "@playwright/test";
import { test, expect } from "./support/fixtures";
import { jobIdByTitle } from "./support/helpers/api";

// Runs in the project after the main one (see playwright.config.ts) because it adds and removes jobs, which would
// change the totals other specs assert on. Each test creates its own job through the import API (no model needed)
// and deletes it through the page, so it passes alone, in any order, and leaves the seeded data as it found it.
async function importJob(api: APIRequestContext, title: string, company: string): Promise<number> {
  const csv = ["Match %,Company,Role Title,Location", `70%,${company},${title},Leeds UK`].join("\n");
  const res = await api.post("/api/jobs/import", { data: { filename: "delete.csv", content_base64: Buffer.from(csv).toString("base64") } });
  expect(res.ok()).toBeTruthy();
  return jobIdByTitle(api, title);
}

test.describe("Delete a job", () => {
  test("from the list: it asks first, Keep leaves the job, and confirming removes it for good", async ({ page, api }) => {
    const title = "Zed Cleanup List Role";
    const id = await importJob(api, title, "Delta Cleanup Ltd");
    await page.goto("/jobs");
    await page.getByLabel("Filter").fill(title);

    await page.getByRole("button", { name: `Delete ${title}` }).click();
    const confirm = page.getByRole("group", { name: `Confirm deleting ${title}` });
    await expect(confirm).toContainText("It cannot be undone.");
    await expect(confirm.getByRole("button", { name: "Keep this job" })).toBeFocused(); // the safe choice has focus
    await expect(confirm.getByLabel(/Type .* to confirm/)).toHaveCount(0); // not applied: no typing needed

    await confirm.getByRole("button", { name: "Keep this job" }).click();
    await expect(confirm).toHaveCount(0);
    await expect(page.getByRole("link", { name: title }).first()).toBeVisible();
    expect((await api.get(`/api/jobs/${id}`)).status()).toBe(200);

    await page.getByRole("button", { name: `Delete ${title}` }).click();
    await page.getByRole("button", { name: "Yes, delete permanently" }).click();
    await expect(page.getByRole("status").filter({ hasText: `Deleted ${title} at Delta Cleanup Ltd.` })).toBeVisible();
    await expect(page.getByRole("link", { name: title })).toHaveCount(0);
    expect((await api.get(`/api/jobs/${id}`)).status()).toBe(404);
  });

  test("an applied job needs its company typed, from the detail page, and then returns to the list", async ({ page, api }) => {
    const title = "Zed Cleanup Applied Role";
    const id = await importJob(api, title, "Orbit Applied Ltd");
    expect((await api.post(`/api/applications/${id}/action`, { data: { action: "applied" } })).ok()).toBeTruthy();

    await page.goto(`/jobs/${id}`);
    await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
    await page.getByRole("button", { name: "Delete this job" }).click();

    const confirm = page.getByRole("group", { name: `Confirm deleting ${title}` });
    await expect(confirm).toContainText("marked applied");
    const typed = confirm.getByLabel("Type Orbit Applied Ltd to confirm");
    await expect(typed).toBeFocused();
    const yes = confirm.getByRole("button", { name: "Yes, delete permanently" });
    await expect(yes).toBeDisabled();
    await typed.fill("Orbit");
    await expect(yes).toBeDisabled();
    await typed.fill("  orbit applied LTD ");
    await expect(yes).toBeEnabled();
    await yes.click();

    await expect(page).toHaveURL(/\/jobs$/);
    expect((await api.get(`/api/jobs/${id}`)).status()).toBe(404);
    await page.getByLabel("Filter").fill(title);
    await expect(page.getByRole("link", { name: title })).toHaveCount(0);
  });

  test("Escape closes the confirm step and the API refuses an applied delete that skips the typing", async ({ page, api }) => {
    const title = "Zed Cleanup Escape Role";
    const id = await importJob(api, title, "Quill Escape Ltd");
    expect((await api.post(`/api/applications/${id}/action`, { data: { action: "applied" } })).ok()).toBeTruthy();

    await page.goto(`/jobs/${id}`);
    await page.getByRole("button", { name: "Delete this job" }).click();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("group", { name: `Confirm deleting ${title}` })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Delete this job" })).toBeVisible();

    const refused = await api.post(`/api/jobs/${id}/delete`, { data: {} });
    expect(refused.status()).toBe(409);
    expect(((await refused.json()) as { detail: { category: string } }).detail.category).toBe("confirmation_required");
    expect((await api.get(`/api/jobs/${id}`)).status()).toBe(200);

    expect((await api.post(`/api/jobs/${id}/delete`, { data: { confirm_text: "Quill Escape Ltd" } })).ok()).toBeTruthy(); // tidy up
  });
});
