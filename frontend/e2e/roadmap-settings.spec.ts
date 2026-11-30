import { test, expect } from "./support/fixtures";
import { resetMilestones } from "./support/helpers/api";
import { seed } from "./support/seed-data";

const [FIRST] = seed.roadmap.milestones;
const TOTAL = seed.roadmap.milestones.length;

test.describe("Roadmap", () => {
  // Put the milestones back after every test, pass or fail, so a failure cannot leak into the next test.
  test.afterEach(async ({ api }) => {
    await resetMilestones(api);
  });

  test("shows the goal and milestones, and a status change survives a reload", async ({ page }) => {
    await page.goto("/roadmap");
    await expect(page.getByText(`${seed.roadmap.goal} (target ${seed.roadmap.target})`)).toBeVisible();
    await expect(page.getByText(`0 of ${TOTAL} milestones done`)).toBeVisible();

    const status = page.getByLabel(`Status for ${FIRST}`);
    await status.selectOption("done");
    await expect(page.getByText(`1 of ${TOTAL} milestones done`)).toBeVisible();

    await page.reload();
    await expect(page.getByLabel(`Status for ${FIRST}`)).toHaveValue("done");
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
