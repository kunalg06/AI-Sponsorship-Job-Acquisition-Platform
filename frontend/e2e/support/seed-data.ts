import data from "./seed-data.json";

/** The seeded jobs and roadmap, shared with seed.py (it reads the same JSON), so specs never retype them. */
export const seed = data;
export const jobCount = Object.keys(data.jobs).length;

/** `82` -> "82% match", the text the job summary strip shows. */
export const matchText = (score: number) => `${score}% match`;
