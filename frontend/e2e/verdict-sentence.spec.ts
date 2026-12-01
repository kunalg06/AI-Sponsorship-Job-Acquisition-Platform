import { test, expect } from "./support/fixtures";
import { jobIdByTitle } from "./support/helpers/api";
import { seed } from "./support/seed-data";

const J = seed.jobs;

// The advisory line the job page reports (the backend's MATCH_THRESHOLD). If it changes, these expectations
// should change on purpose: the sentence states the line it compares against.
const LINE = 70;

// The one-sentence verdict under a job's title states what is known and what is not, from facts already on
// the page. It must never rate the job, predict a visa outcome, or claim eligibility.
test.describe("Job page verdict sentence", () => {
  const sentence = (page: import("@playwright/test").Page) => page.locator("header p").filter({ hasText: /;.*;/ });

  test("a register match says a licence exists, not that this role will be sponsored", async ({ page, openJob }) => {
    await openJob(J.senior.title);
    await expect(sentence(page)).toHaveText(
      `The employer is on the sponsor register (a licence exists, not a promise for this role); the match is ${J.senior.score}%, at or above the ${LINE}% advisory line; salary as stated: ${J.senior.salary}.`,
    );
  });

  test("not on the register and no salary in the posting are stated as facts", async ({ page, openJob }) => {
    await openJob(J.ml.title);
    await expect(sentence(page)).toHaveText(
      `The employer is not on the sponsor register; the match is ${J.ml.score}%, at or above the ${LINE}% advisory line; the posting states no salary.`,
    );
  });

  test("an approximate match and a match below the line are both said plainly", async ({ page, openJob }) => {
    await openJob(J.platform.title);
    await expect(sentence(page)).toHaveText(
      `The employer's name only approximately matches the register; the match is ${J.platform.score}%, below the ${LINE}% advisory line; salary as stated: ${J.platform.salary}.`,
    );
  });

  test("a score exactly on the line counts as at or above it", async ({ page, openJob }) => {
    expect(J.apply.score).toBe(LINE);
    await openJob(J.apply.title);
    await expect(sentence(page)).toContainText(`the match is ${LINE}%, at or above the ${LINE}% advisory line`);
  });

  test("a job still being scored says so instead of showing a score or a failure", async ({ page, openJob }) => {
    await openJob(J.scoring.title);
    await expect(sentence(page)).toContainText("the match is being scored");
    await expect(sentence(page)).not.toContainText("advisory line");
  });

  for (const [kind, wording] of [
    ["confirmed", "You confirmed that the employer sponsors"],
    ["not_applicable", "You set the UK register as not applicable"],
  ] as const) {
    test(`your own sponsorship override (${kind}) is attributed to you, not to the register`, async ({ page, api, openJob }) => {
      const id = await jobIdByTitle(api, J.docs.title);
      expect((await api.post(`/api/jobs/${id}/sponsor-override`, { data: { kind } })).ok()).toBe(true);
      try {
        await openJob(J.docs.title);
        await expect(sentence(page)).toContainText(`${wording}; the match is ${J.docs.score}%`);
        await expect(sentence(page)).not.toContainText("sponsor register");
      } finally {
        await api.post(`/api/jobs/${id}/sponsor-override`, { data: { kind: "clear" } }); // leave the seeded job as it was
      }
    });
  }

  test("on every seeded job it is one sentence of three clauses that never rates the job or claims eligibility", async ({ page, api }) => {
    const jobs = (await (await api.get("/api/jobs?limit=500")).json()) as { id: number; job_title: string }[];
    expect(jobs.length).toBeGreaterThan(5);
    // Words that would rate a job, predict an outcome or claim eligibility. None belongs in a statement of facts.
    const judging = /\b(eligible|eligibility|qualif\w*|suitable|good|great|excellent|strong|weak|poor|recommend\w*|should|likely|unlikely|guarantee\w*|will (be )?sponsor\w*|apply now|worth)\b/i;
    for (const job of jobs) {
      await page.goto(`/jobs/${job.id}`);
      await expect(page.getByRole("heading", { level: 1, name: job.job_title })).toBeVisible();
      const el = sentence(page);
      await expect(el, job.job_title).toHaveCount(1);
      const text = (await el.innerText()).trim();
      expect(text, job.job_title).toMatch(/^[^;]+; [^;]+; .+\.$/); // sponsor; match; salary
      expect(text, job.job_title).not.toMatch(judging);
    }
  });
});
