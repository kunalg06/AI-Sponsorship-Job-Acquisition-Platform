import type { JobRow } from "@/lib/api";

/** A job needs the user's decision: its stage says so, or its sponsor result is approximate / unverifiable and not yet settled by them. */
export const needsReview = (j: JobRow) =>
  j.workflow_stage === "REVIEW_REQUIRED" ||
  (j.sponsor_status !== null && ["fuzzy_match", "cannot_verify"].includes(j.sponsor_status) && !j.sponsor_override);
