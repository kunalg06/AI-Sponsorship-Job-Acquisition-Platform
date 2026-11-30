import { expect, type APIRequestContext, type Page } from "@playwright/test";

/** Look a seeded job up by its title (ids depend on insertion order; titles are stable). */
export async function jobIdByTitle(api: APIRequestContext, title: string): Promise<number> {
  const res = await api.get("/api/jobs?limit=500");
  const jobs = (await res.json()) as { id: number; job_title: string }[];
  const job = jobs.find((j) => j.job_title === title);
  if (!job) throw new Error(`Seeded job not found: ${title}`);
  return job.id;
}

/** Check a download link serves a real PDF: status, content type and the %PDF magic bytes. */
export async function expectPdfAt(page: Page, href: string): Promise<void> {
  const res = await page.request.get(href);
  expect(res.status()).toBe(200);
  expect(res.headers()["content-type"]).toBe("application/pdf");
  expect((await res.body()).subarray(0, 4).toString()).toBe("%PDF");
}

/** Put every roadmap milestone back to pending, so a test that changes one never leaks into the next. */
export async function resetMilestones(api: APIRequestContext): Promise<void> {
  const road = (await (await api.get("/api/roadmap")).json()) as { milestones: { id: number; status: string }[] };
  for (const m of road.milestones.filter((m) => m.status !== "pending")) {
    await api.post(`/api/roadmap/milestones/${m.id}`, { data: { status: "pending" } });
  }
}
