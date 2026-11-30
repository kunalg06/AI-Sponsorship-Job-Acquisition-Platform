import { test as base, expect, type APIRequestContext } from "@playwright/test";
import { jobIdByTitle } from "../helpers/api";

type Fixtures = {
  /** Direct client for the test API (port 8100), for setup and checks that need no UI. */
  api: APIRequestContext;
  /** Open a seeded job's page by title and wait for it to render. */
  openJob: (title: string) => Promise<number>;
};

export const test = base.extend<Fixtures>({
  api: async ({ playwright }, use) => {
    const ctx = await playwright.request.newContext({ baseURL: process.env.API_URL ?? "http://127.0.0.1:8100" });
    await use(ctx);
    await ctx.dispose();
  },
  openJob: async ({ page, api }, use) => {
    await use(async (title) => {
      const id = await jobIdByTitle(api, title);
      await page.goto(`/jobs/${id}`);
      await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
      return id;
    });
  },
});

export { expect };
