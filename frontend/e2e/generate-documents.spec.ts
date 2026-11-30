import path from "node:path";
import { test, expect } from "./support/fixtures";
import { seed } from "./support/seed-data";

// Runs in the "imports" project, after everything else: it uploads a CV, and the Profile specs assert
// there is none. The model is a small stand-in server (support/fake-ollama.mjs), so the real app code
// runs end to end (upload -> read CV -> generate -> save -> download) without Ollama.
const CV = path.join(__dirname, "support", "fixtures", "cv.docx");

test.describe("Generate documents", () => {
  test("a CV is uploaded, documents are generated for a job, downloaded, and reused when nothing changed", async ({ page, openJob }) => {
    await test.step("upload a CV on the Profile page", async () => {
      await page.goto("/profile");
      await page.getByLabel(/Upload your CV/).setInputFiles(CV);
      await expect(page.getByRole("status").filter({ hasText: "Saved cv.docx" })).toBeVisible();
    });

    await openJob(seed.jobs.genflow.title);
    const generate = page.getByRole("button", { name: "Generate resume and cover letter" });

    await test.step("generate: shows the result and the no-send notice, and keeps the CV wording when the model changes nothing", async () => {
      await generate.click();
      const result = page.getByRole("status").filter({ hasText: "Newly generated" });
      await expect(result).toBeVisible();
      await expect(result).toContainText("Nothing has been sent");
      // The stand-in model proposes no rewrites, and the app must then keep the CV's own wording rather than invent any.
      await expect(result).toContainText("keeps your original wording");
    });

    await test.step("every saved file is listed and downloads", async () => {
      const files = page.getByRole("table", { name: "Generated files for this job" });
      await expect(files.getByRole("row", { name: /Cover letter/ }).first()).toBeVisible();
      await expect(files.getByRole("row", { name: /resume/i }).first()).toBeVisible();
      const hrefs = await files.getByRole("link", { name: /Download/ }).evaluateAll((links) => links.map((a) => (a as HTMLAnchorElement).getAttribute("href")!));
      expect(hrefs.length).toBeGreaterThanOrEqual(2);
      for (const href of hrefs) {
        const res = await page.request.get(href);
        expect(res.status(), href).toBe(200);
        expect((await res.body()).length, href).toBeGreaterThan(0);
      }
    });

    await test.step("generating again with nothing changed reuses the saved version", async () => {
      const before = await page.getByRole("table", { name: "Generated files for this job" }).getByRole("row").count();
      await openJob(seed.jobs.genflow.title); // reload the page, as a returning user would
      await generate.click();
      await expect(page.getByRole("status").filter({ hasText: "Unchanged inputs - reused saved version" })).toBeVisible();
      await expect(page.getByRole("table", { name: "Generated files for this job" }).getByRole("row")).toHaveCount(before);
    });
  });
});
