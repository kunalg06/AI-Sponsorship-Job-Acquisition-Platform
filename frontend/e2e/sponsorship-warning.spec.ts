import type { APIRequestContext } from "@playwright/test";
import { test, expect } from "./support/fixtures";
import { jobIdByTitle } from "./support/helpers/api";

// Runs with the specs that add data (see playwright.config.ts): each test imports its own job through the digest
// import (no model needed; the notes become part of the posting text) and deletes it afterwards.
const created: number[] = [];

async function importJob(api: APIRequestContext, title: string, notes: string): Promise<number> {
  const csv = ["Company,Role Title,Location,Notes", `Zephyr Advert Ltd,${title},Leeds UK,"${notes}"`].join("\n");
  const res = await api.post("/api/jobs/import", { data: { filename: "advert.csv", content_base64: Buffer.from(csv).toString("base64") } });
  expect(res.ok()).toBeTruthy();
  const id = await jobIdByTitle(api, title);
  created.push(id);
  return id;
}

test.describe("What the advert says about sponsorship", () => {
  test.afterEach(async ({ api }) => {
    for (const id of created.splice(0)) await api.post(`/api/jobs/${id}/delete`, { data: {} });
  });

  test("a refusal is quoted on the job page and badged in the list, and blocks nothing", async ({ page, api }) => {
    const title = "Zed Advert Refusal Role";
    const sentence = "We are unable to provide visa sponsorship.";
    const id = await importJob(api, title, sentence);

    await page.goto(`/jobs/${id}`);
    const warning = page.getByRole("alert").filter({ hasText: "This advert says it will not sponsor" });
    await expect(warning.locator("blockquote")).toContainText(sentence);
    await expect(page.getByRole("list", { name: "Summary" })).toContainText("Advert: no sponsorship");
    await expect(warning).toContainText("came from an imported sheet");
    await expect(page.getByText("read the sponsorship wording quoted below")).toBeVisible();
    await expect(page.getByRole("button", { name: /generate/i }).first()).toBeEnabled();

    await page.goto("/jobs");
    await page.getByLabel("Filter").fill(title);
    await expect(page.getByRole("row").filter({ hasText: title })).toContainText("Advert: no sponsorship");
  });

  test("a bare right-to-work requirement is worded as a requirement, and a silent advert shows nothing", async ({ page, api }) => {
    const asks = await importJob(api, "Zed Advert Requirement Role", "You must have the right to work in the UK.");
    const silent = await importJob(api, "Zed Advert Silent Role", "A friendly team.");

    await page.goto(`/jobs/${asks}`);
    await expect(page.getByText("This advert asks for an existing right to work")).toBeVisible();
    await expect(page.getByRole("list", { name: "Summary" })).toContainText("Advert: needs right to work");

    await page.goto(`/jobs/${silent}`);
    await expect(page.getByRole("heading", { name: "Zed Advert Silent Role" })).toBeVisible();
    await expect(page.getByText(/This advert (says|asks)/)).toHaveCount(0);
    await expect(page.getByText(/^Advert:/)).toHaveCount(0);
  });
});
