import type { APIRequestContext } from "@playwright/test";

/** Look a seeded job up by its title (ids depend on insertion order; titles are stable). */
export async function jobIdByTitle(api: APIRequestContext, title: string): Promise<number> {
  const res = await api.get("/api/jobs?limit=500");
  const jobs = (await res.json()) as { id: number; job_title: string }[];
  const job = jobs.find((j) => j.job_title === title);
  if (!job) throw new Error(`Seeded job not found: ${title}`);
  return job.id;
}
