// API client only. No business rules live here: every value shown comes from FastAPI.

export type DbHealth = { exists: boolean; readable: boolean; rows: number | null };
export type Health = { status: "ok" | "degraded"; databases: Record<string, DbHealth> };
export type Config = {
  databases: Record<string, string>;
  generated_dir: string;
  gemini_api_key_set: boolean;
};
export type LlmStatus = {
  reachable?: boolean;
  model_installed?: boolean;
  hint?: string;
  [k: string]: unknown;
};

export class ApiError extends Error {
  retryable: boolean;
  /** The API's machine-readable reason (for example "confirmation_required"), when it gave one. */
  category?: string;
  /** The HTTP status, when the backend answered. */
  status?: number;
  constructor(message: string, retryable = false, category?: string, status?: number) {
    super(message);
    this.retryable = retryable;
    this.category = category;
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, { cache: "no-store", ...init });
  } catch {
    throw new ApiError("Backend unreachable. Start it with: uv run python -m api", true);
  }
  if (!res.ok) {
    let message = `Backend returned ${res.status} for ${path}`;
    let retryable = false;
    let category: string | undefined;
    try {
      const body = await res.json();
      const d = body?.detail;
      if (typeof d === "string") message = d;
      else if (d?.message) {
        message = d.message;
        retryable = !!d.retryable;
        category = typeof d.category === "string" ? d.category : undefined;
      } else if (Array.isArray(d) && d[0]?.msg) message = d[0].msg;
    } catch {
      /* keep default message */
    }
    throw new ApiError(message, retryable, category, res.status);
  }
  return (await res.json()) as T;
}

const get = <T>(path: string) => request<T>(path);
const post = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body ?? {}) });

// ---- jobs (Phase 4). Every value below is computed by FastAPI.
export type Extraction = {
  job_title: string;
  company_name: string | null;
  is_agency_posting: boolean;
  agency_name: string | null;
  client_name: string | null;
  recruiter_name: string | null;
  recruiter_contact: string | null;
  location: string | null;
  salary_raw: string | null;
  employer_name_for_sponsor_check: string | null;
};
/** What the advert text itself says: it refuses sponsorship, or asks for a right to work you already hold. */
export type SponsorshipLevel = "refused" | "right_to_work";
export type JobRow = {
  sponsorship_flag: SponsorshipLevel | null;
  id: number;
  job_title: string;
  company_name: string | null;
  location: string | null;
  source: string | null;
  apply_url: string | null;
  workflow_stage: string | null;
  sponsor_status: string | null;
  salary_raw: string | null;
  match_score: number | null;
  imported_match_score: number | null;
  applied_status: string | null;
  sponsor_override: string | null;
  created_at: string;
};
export type JobDetail = {
  id: number;
  workflow_stage: string | null;
  applied_status: string | null;
  stage_error: { stage?: string; message?: string; retryable?: boolean; at?: string } | null;
  created_at: string;
  source: string | null;
  apply_url: string | null;
  extracted: Extraction;
  sponsorship_statement: { level: SponsorshipLevel; sentences: string[] } | null;
  sponsor: { status: string | null; reason: string | null; matched_name: string | null; rating: string | null; route: string | null; town_city: string | null; county: string | null; checked_at: string | null };
  salary: { text: string | null };
  sponsor_override: { kind: "confirmed" | "not_applicable"; note: string | null; at: string | null } | null;
  stage_times: Record<"sponsor" | "salary" | "match", { started_at: string | null; finished_at: string | null }>;
  match: { score: number | null; verdict: string | null; threshold: number; method: string; matched_skills: string[]; missing_skills: string[]; reasoning: string | null; checked_at: string | null };
  imported: { match_score: number | null; sponsor_status: string | null; notes: string | null; row: Record<string, string> | null };
  unresolved: string[];
  raw_text: string;
  disclaimer: string;
};
export type DuplicateRef = { id: number; job_title: string; company_name: string | null; location: string | null; workflow_stage: string | null; created_at: string; reason: string };
export type IntakeResult =
  | { outcome: "created"; job_id: number; job: JobDetail }
  | { outcome: "duplicate_review"; duplicates: DuplicateRef[]; extraction: Extraction };
export type ImportReport = {
  file: string;
  rows_read: number;
  imported: { row: number; job_id: number; company: string; title: string }[];
  duplicates: { row: number; company: string; title: string; existing_job_id: number }[];
  skipped: { row: number; reason: string }[];
  missing_columns: string[];
  unrecognised_columns: string[];
};

export type DeletedJob = { deleted: boolean; job_id: number; company_name: string | null; job_title: string; files_removed: number };
export type GenDoc = { id: number; job_id: number; kind: string; model: string; prompt_version: string; filename: string; created_at: string; input_hash: string };
export type GenResult = { cached: boolean; documents: GenDoc[]; evidence_notes: string[]; portfolio_gaps: string[]; warnings: string[]; notice: string; seconds?: number };
export type RecentApplication = {
  id: number;
  job_title: string;
  company_name: string | null;
  location: string | null;
  salary_raw: string | null;
  apply_url: string | null;
  applied_at: string;
  sponsor_status: string | null;
  sponsor_override: string | null;
  sponsorship_flag: SponsorshipLevel | null;
  match_score: number | null;
  folder: string | null;
  documents: (GenDoc & { exists: boolean })[];
};
export type ProfileInfo = {
  has_resume: boolean;
  profile: { full_name: string | null; years_experience: number | null; seniority: string; core_skills: string[]; domains: string[]; past_roles: string[]; summary: string } | null;
  resume_chars: number;
  file: { name: string | null; uploaded_at: string | null; has_word_template: boolean } | null;
  note: string | null;
};
export type OutreachMsg = { id: number; channel: string; contact_name: string; char_count: number; created_at: string; message: string | null; write_failed: boolean };
export type Reminder = { job_id: number; job_title: string; company_name: string | null; applied_at: string; milestone: number };
export type Application = { id: number; job_title: string; company_name: string | null; applied_at: string; due_milestone: number | null };
export type Milestone = { id: number; month_label: string; title: string; status: "pending" | "in_progress" | "done"; sort_order: number };
export type Roadmap = { goal: { description: string; target_date: string } | null; milestones: Milestone[] };

export const api = {
  health: () => get<Health>("/health"),
  config: () => get<Config>("/config"),
  llmStatus: () => get<LlmStatus>("/llm/status"),
  jobs: () => get<JobRow[]>("/jobs"),
  job: (id: number) => get<JobDetail>(`/jobs/${id}`),
  intake: (body: { raw_text: string; apply_url?: string | null; extraction?: Extraction; confirm_new?: boolean }) =>
    post<IntakeResult>("/jobs/intake", body),
  rerun: (id: number) => post<JobDetail>(`/jobs/${id}/rerun`),
  generateDocs: (id: number, force = false) => post<GenResult>(`/jobs/${id}/documents`, { force }),
  docHistory: (id: number) => get<GenDoc[]>(`/jobs/${id}/documents`),
  draftOutreach: (id: number, body: { channel: string; contact_name: string; contact_title?: string | null; purpose?: string | null }) =>
    post<OutreachMsg>(`/jobs/${id}/outreach`, body),
  outreach: (id: number) => get<OutreachMsg[]>(`/jobs/${id}/outreach`),
  setApplication: (id: number, action: "applied" | "discarded" | "undo") => post<{ applied_status: string }>(`/applications/${id}/action`, { action }),
  /** Permanent. An applied job also needs the company name (or the title, with no company) as confirmText. */
  deleteJob: (id: number, confirmText?: string) => post<DeletedJob>(`/jobs/${id}/delete`, { confirm_text: confirmText ?? null }),
  applications: () => get<Application[]>("/applications"),
  reminders: () => get<Reminder[]>("/reminders"),
  completeReminder: (id: number, milestone: number) => post<{ changed: boolean }>(`/applications/${id}/reminders/complete`, { milestone }),
  roadmap: () => get<Roadmap>("/roadmap"),
  setMilestone: (id: number, status: string) => post<Milestone>(`/roadmap/milestones/${id}`, { status }),
  sponsorOverride: (id: number, kind: "confirmed" | "not_applicable" | "clear", note?: string) => post<JobDetail>(`/jobs/${id}/sponsor-override`, { kind, note: note || null }),
  recentApplications: () => get<RecentApplication[]>("/applications/recent"),
  profile: () => get<ProfileInfo>("/profile"),
  uploadResume: (filename: string, content_base64: string) => post<ProfileInfo>("/profile/resume", { filename, content_base64 }),
  importDigest: (filename: string, content_base64: string) => post<ImportReport>("/jobs/import", { filename, content_base64 }),
};
