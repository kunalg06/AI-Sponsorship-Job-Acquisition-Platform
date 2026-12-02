# Product & Engineering Specification
# AI Sponsorship Job Acquisition Platform

**Status:** Ready for implementation  
**Version:** 1.0  
**Date:** 27 November 2026  
**Owner:** Kunal Gaikwad  
**Deployment target for this phase:** Local Windows machine  
**Future deployment:** Vercel, to be evaluated only after the local version is stable

---

## 1. Purpose

Build one local application that brings the existing UK sponsorship-checking Python project and the separate job-digest workflow into a single, maintainable system.

The application helps one candidate find and assess UK Skilled Worker opportunities, verify sponsorship and salary eligibility, compare roles against their profile, prepare application documents, and track follow-ups.

The product optimizes for **interview rate and reliable decisions**, not application volume, architectural complexity, or the number of AI agents.

This is a single-user personal tool, not a multi-tenant SaaS product.

## 2. Product principles

1. **Local-first:** normal application use, data storage, and AI inference run on the user's Windows machine.
2. **Preserve working business logic:** migrate and wrap existing capabilities before rewriting them.
3. **Deterministic by default:** use ordinary Python functions for register lookups, salary calculations, database operations, deduplication, workflow state, and reminders.
4. **AI where it adds value:** use the local LLM for unstructured text extraction, ambiguous classification assistance, profile-fit explanations, and document drafting.
5. **Evidence before verdict:** keep source evidence, confidence, and uncertainty visible. Never turn an unknown into a confirmed result.
6. **Human control:** the user reviews and performs all external actions. No automatic applications, message sending, or risky scraping.
7. **Small and testable:** prefer a modular monolith and a linear workflow over distributed services or multi-agent orchestration.
8. **Protect existing data:** preserve the four independent SQLite databases and take backups before any migration that could change data.

## 3. Scope

### 3.1 V1 must include

- UK Worker and Temporary Worker sponsor-register ingestion and lookup.
- Job intake from pasted job-description text.
- Job/company normalization and duplicate detection.
- Sponsor-status checking with explicit uncertain and redacted-client handling.
- Skilled Worker salary-threshold checking and SOC-code assistance.
- Job-to-profile match scoring and an explainable match summary.
- Tailored CV, ATS-friendly CV, cover-letter, and outreach-draft generation.
- Evidence checks against the user's supplied CV/profile and GitHub projects where available.
- Application tracking by `(company, role)`.
- Applied/discard actions and day 3 / 7 / 14 follow-up reminders.
- Goal and interview-preparation roadmap.
- Local dashboard and settings for model configuration.
- Background scheduling for safe local maintenance/reminders where useful.
- Import of the existing job-digest spreadsheet as an additional intake path, without replacing the core paste-in flow.
- Regression tests for migrated functionality.

### 3.2 Explicitly out of scope for V1

- Multi-tenant accounts, authentication, billing, or SaaS administration.
- LangGraph or another agent-orchestration framework.
- Autonomous multi-agent collaboration.
- Automatic application submission or browser-based submit-click automation.
- Automatic sending of recruiter messages, emails, or LinkedIn messages.
- LinkedIn scraping or automated contact discovery.
- Broad scraping of job boards or ATS platforms.
- Firecrawl as a required dependency.
- Qdrant/vector database; SQLite and ordinary relational lookups are sufficient at this scale.
- Full enrichment of every sponsor-register row.
- Cloud deployment and Vercel integration before local acceptance.
- Gmail integration and daily AI coach digest (possible V2).
- Automatic decisions that claim an employer will sponsor a particular role solely because it appears on the sponsor register.

### 3.3 Deferred until real usage justifies it

- URL fetching or browser extension/bookmarklet for job capture.
- Additional permitted job-source integrations (official APIs, feeds, or employer-provided feeds).
- Outcome feedback analytics for CV versions, outreach templates, channels, and interview conversion.
- Gmail read-only integration for a user-selected label/folder.
- Daily prioritized coach digest.
- Dedicated job-discovery agent, only if measured workflow complexity justifies it.

## 4. Users and primary workflows

### Primary user
One candidate searching for a UK Skilled Worker sponsorship role.

### Core workflow
1. User pastes a job description or imports a previously collected job record.
2. System extracts structured fields and records the source.
3. System normalizes the employer and role and checks for duplicates.
4. System checks the official sponsor register.
5. System assists with SOC-code mapping and evaluates salary eligibility.
6. System scores the job against the user's profile and explains the score.
7. Eligible, sufficiently relevant roles enter the review queue.
8. User reviews the evidence and chooses whether to tailor documents.
9. System generates tailored documents and outreach drafts.
10. User manually applies or contacts the recruiter.
11. User marks the role Applied or Discarded.
12. System surfaces follow-up reminders and tracks outcomes.

A failed or uncertain stage must not silently pass as a successful stage.

## 5. Functional requirements

### FR-01 — Sponsor register ingestion

- Source the UK Worker and Temporary Worker sponsor register from the official GOV.UK publication.
- Support downloading/importing the current CSV and refreshing it periodically on user request.
- Normalize organization names during ingestion:
  - trim and normalize whitespace;
  - separate `T/A` and “trading as” names into aliases;
  - normalize common `LIMITED` / `LTD` suffix variants;
  - preserve the original published name.
- Store the register as a lookup dataset, including the Skilled Worker route and relevant rating/type fields.
- Do not enrich the entire register up front. Enrichment, if added, is lazy and limited to employers attached to jobs under review.
- Record source URL, retrieval/import timestamp, and source file identity.

### FR-02 — Job intake

V1 intake methods:
- Paste raw job-description text into the application.
- Import rows from the user's existing job-digest XLSX/CSV export.

The pasted text may contain:
- employer;
- agency/recruiter;
- a separately named end client;
- role title;
- location;
- salary;
- posting date;
- job description and requirements;
- application URL.

The extraction layer must allow missing and redacted fields. It must not invent a client, employer, salary, location, or date.

URL fetching is deferred. The system must retain the supplied URL as a reference but must not crawl a job board by default.

### FR-03 — Job normalization and deduplication

- Normalize company, title, location, and URLs for comparison.
- Use a stable fingerprint based on normalized employer, role, location, and canonicalized source URL where available.
- Treat duplicate detection as an application-service responsibility; do not assume the legacy `jobs` table has a database uniqueness constraint.
- On a likely duplicate, show the existing record and allow the user to review/update rather than silently inserting another copy.
- Preserve the original source text and imported fields.
- Preserve original match scores and notes from imported job digests as source-provided values; do not overwrite them with newly calculated scores.

### FR-04 — Sponsor status

Use explicit verdicts consistent with the existing domain conventions:

- `CONFIRMED`
- `FUZZY_MATCH`
- `NOT_FOUND`
- `CANNOT_VERIFY`
- `USER_CONFIRMED`

The app's user override is `confirmed` (the user has confirmed the employer sponsors), `not_applicable` (for example the role is outside the UK), or cleared. `USER_FLAGGED` exists only in the legacy command-line digest tool (`jobs/digest_sponsor.py`); it is not part of the app's override. (Revised 2026-11-30 to match what shipped.)

Rules:
- Clearly named direct employer: normalize and look up against the register.
- Agency-only post with redacted/unknown client: `CANNOT_VERIFY`; never guess.
- User-provided actual employer: check that employer as the direct employer.
- A register match confirms that the organization holds a relevant licence; it does **not** confirm that the employer will sponsor this specific vacancy.
- Preserve the matched register row/name and explain fuzzy matches.
- Allow a user override with an audit record and timestamp.
- Show what the advert itself says, beside the register result and never merged with it: a statement that sponsorship is not offered, or a requirement for an existing right to work with no offer of sponsorship. Found by a fixed phrase list (no model), quoted from the posting, a warning only. No warning never means the employer will sponsor. (Added 2026-12-02.)

### FR-05 — Salary and SOC eligibility

*Revised 2026-11-30 to match what shipped: the app no longer applies the SOC threshold to a job.*

- A job's salary is copied exactly as the posting states it. If the posting gives none, it is shown as "not stated". The app never infers, converts, or invents a salary.
- A missing salary does not block a job or create a review item.
- The GOV.UK general threshold and SOC going rates are available as a separate calculator (`jobs/salary_check.py`, `POST /api/salary/check`, and the MCP tool). It uses a small, manually seeded table of IT/software/data occupations, and its source pages are listed in the module. Its result is guidance for the user to check, not an eligibility decision.
- Where the calculator cannot decide (no salary, unmatched occupation), it says so rather than returning a false pass.
- The calculator's data must be re-checked against GOV.UK periodically; its source dates are in `jobs/salary_check.py`.

The application must not present immigration eligibility as legal advice or imply a visa outcome.

### FR-06 — Profile match scoring

- Compare the job description with the user's saved resume/profile and skills.
- Produce a numeric score and an explanation of:
  - matching skills and experience;
  - missing or weak requirements;
  - domain relevance;
  - seniority/location/salary fit where supported by data.
- Keep the scoring method versioned and testable.
- Begin with a configurable threshold around 70% as a provisional default; tune using actual application/interview outcomes.
- Keep imported third-party match scores separate from the application's own score.
- Do not invent experience, skills, metrics, or project claims.

### FR-07 — Resume and cover-letter tailoring

*Revised 2026-12-02 to match what shipped: a resume rewrite is checked against the resume text only (the saved CV plus the base template's text), not the parsed profile, which is a model's reading of the same text. A rewrite that names a tool, language, platform or AI concept the CV does not show is dropped with a warning. The check covers a fixed vocabulary of named skills; it does not check invented numbers or seniority words. A concept the CV only shows loosely ("agents" for "AI agents") may be used in a rewrite but is still listed as a gap, because the CV does not name it.*

- Generate a role-specific resume, ATS-friendly version, and cover letter.
- Ground claims in the saved base resume and verified project evidence.
- Where a claim is not supported, flag it as a portfolio/profile gap rather than adding it.
- Support DOCX output using `python-docx`.
- Cache generated output using a content hash of the source resume/profile, job description, prompt/template version, grounding-guard version, and model identity.
- Keep previous generated versions and their metadata.
- Require user review before use or external submission.

### FR-08 — Outreach drafts

- Generate channel-aware drafts from one user-approved narrative core.
- Respect channel length limits, including LinkedIn connection-note limits when configured.
- Support recruiter/contact details entered manually by the user.
- Do not scrape LinkedIn or automatically send messages.
- Save drafts for review and editing.

### FR-09 — Application tracker and reminders

- Track each `(company, role)` pair independently.
- Keep the core actions simple:
  - `APPLIED`
  - `DISCARDED`
- Record status changes and timestamps.
- The user may take back either decision (**undo**). The job returns to undecided, its follow-up reminders are removed, and nothing else about the job (sponsor result, salary, match, documents) changes. Its workflow stage is recomputed from what the job has (see section 8), never restored from memory.
  - Undo is recorded in the same audit log as the original action.
  - Undo is available in the web app only; it is not an MCP tool.
  - Undoing a job that is neither applied nor discarded is refused and changes nothing.
- The user may permanently **delete** a job (applied, discarded or only generated) in the web app, from the Jobs list or the job page. *Added 2026-12-02.*
  - It removes the job, its generated-document, outreach and contact records, their files under the generated-documents folder, and its follow-up reminders. It cannot be undone.
  - The user confirms first. An applied job also needs its company name (or job title, when there is no company) typed; the API enforces this too.
  - A file that cannot be removed (for example open in Word) stops the delete: the job stays in the app (files already removed stay removed), and the same action can be repeated.
  - It is recorded in the audit log (job id, company, title, applied status and date, time of deletion), never with the posting or documents.
  - Delete is available in the web app only; it is not an MCP tool.
- After Applied, surface follow-up reminders at day 3, day 7, and day 14.
- Reminders are local notifications/dashboard items with a draft where appropriate; never auto-send.
- Avoid duplicate reminders when the scheduler runs more than once.

### FR-10 — Goal and preparation roadmap

- Maintain the goal of securing a UK sponsorship role.
- Keep interview preparation running in parallel with active applications.
- Cover DSA, AI/ML system design, and AI coding-interview practice.
- Evaluate proposed new goals/certifications against actual job-posting evidence, time cost, and displaced preparation/application work.
- Allow the user to edit the roadmap and mark progress.

### FR-11 — Job digest import

- Support the supplied `UK_Job_Digest_2026-11-27.xlsx` structure:
  - Match %
  - Company
  - Role Title
  - Location
  - Sponsor Status
  - Posted Date
  - Days Since Posted
  - Salary
  - Apply
  - Job URL
  - Date Found
  - Notes
- Map these values into source/import metadata and the relevant job fields.
- Preserve the source row and notes.
- Treat imported sponsor status as an external assertion until independently checked against the official register.
- Keep imported match score separate from the platform's own score.
- Handle missing columns and malformed rows with a clear import report.
- Do not make the spreadsheet a mandatory runtime dependency.

## 6. Non-functional requirements

### NFR-01 — Local operation
- Run on Windows.
- No cloud service is required for core workflows.
- Frontend and backend communicate over localhost.
- Ollama is accessed through its local HTTP API.
- The application should explain clearly when Ollama is unavailable and provide a retry/configuration path.

### NFR-02 — Reliability
- Each workflow stage records status, start/end time, errors, and relevant source/evidence references.
- Failed stages can be retried without duplicating completed work.
- Database connections are short-lived and safely closed.
- Use SQLite transactions for multi-step writes.
- Preserve the four existing database files as separate stores during initial migration.

### NFR-03 — Privacy and security
- Keep API keys and secrets in `.env`; provide `.env.example` with names and descriptions but no secrets.
- Never commit `.env`, database files, generated CVs, or private profile documents.
- Bind local services to localhost by default.
- Do not expose the local API to the public network by default.
- Do not log full resumes, secrets, or unnecessary personal data.
- Validate uploaded files and enforce reasonable file-size/type limits.
- Provide a clear backup/restore procedure for all four SQLite databases and generated documents.

### NFR-04 — Performance
- Avoid loading/enriching the entire sponsor register into an LLM context.
- Use indexed SQLite lookups and lazy enrichment.
- Cache LLM outputs by content hash.
- Run longer imports/generation tasks as background jobs with visible progress.
- Do not add a vector database unless measured retrieval needs justify it.

### NFR-05 — Accessibility and usability
- Responsive desktop-first dashboard.
- Clear navigation and consistent components.
- Keyboard-operable controls and visible focus states.
- Status must not be communicated by color alone.
- Design loading, empty, success, validation, and error states.
- Preserve form input after validation errors.
- Handle long employer names, titles, URLs, and notes without clipping.
- Respect reduced-motion preferences.

## 7. Technical architecture

### 7.1 Architecture decision

Use a **modular monolith**:

- Next.js + TypeScript frontend.
- Python + FastAPI backend.
- Existing Python domain logic and SQLite stores.
- Local Ollama/Qwen through a provider abstraction.
- A deterministic workflow orchestrator that calls domain services in sequence.
- No microservices and no multi-agent framework in V1.

### 7.2 Component responsibilities

#### Next.js frontend
- Dashboard and navigation.
- Job intake and spreadsheet import screens.
- Job review queue and job details.
- Sponsor/salary evidence views.
- Match explanation.
- CV/document review and download.
- Application tracker and reminders.
- Roadmap and settings.
- API client only; no business rules duplicated in TypeScript.

#### FastAPI backend
- REST API and request validation.
- Authentication is not required for the localhost-only single-user V1.
- Service-layer entry points for all business operations.
- Workflow orchestration and job status reporting.
- Local file handling and document generation.
- Scheduler integration or a dedicated local worker process.
- Centralized error translation and structured logging.

#### Python domain layer
Preserve and reuse existing domain modules for:
- sponsor register normalization/ingestion;
- sponsor checks;
- salary/SOC checks;
- job intake, matching, and tracking;
- resume tailoring and outreach;
- roadmap;
- MCP tools.

The new API and UI must call these domain services rather than reimplementing their logic.

#### LLM provider interface
Create one provider abstraction used by extraction, classification assistance, matching explanations, CV tailoring, and outreach.

Initial provider:
- Ollama local API.
- Qwen model, configurable by model name in settings/environment.
- Default model may be set to the already-installed Qwen model after verifying its exact local tag.

The provider interface should support:
- structured JSON output where supported;
- timeout and retry policy;
- model identity and prompt version metadata;
- schema validation;
- clear handling of malformed/empty responses;
- test injection/mocking.

A future Gemini or hosted provider may be added behind the same interface, but local Ollama is the default and no hosted provider is required for V1.

### 7.3 Data stores

Retain these four independent SQLite databases initially:

- `sponsors.db`
- `jobs.db`
- `profile.db`
- `roadmap.db`

Do not merge them during the UI/backend migration. Do not assume uploaded ZIP files contain the user's local database rows. Locate and back up the actual local database files before migration.

Generated documents should live under a configurable local output directory, outside source control.

### 7.4 MCP

- Preserve the existing MCP server and its four tools:
  - `check_sponsor`
  - `check_salary_threshold`
  - `track_application`
  - `list_applications`
- `track_application` accepts only `applied` and `discarded`. Undo and delete (FR-09) are web-app actions and are deliberately not exposed through MCP, so an MCP client cannot reverse a decision the user made or erase a record. (The typed confirmation guards against mistakes in the app; it is not access control, which this single-user local API does not have.)
- Keep MCP wrappers thin and delegate to the same domain/service functions.
- Do not make MCP a prerequisite for the web UI.
- Do not duplicate business logic in MCP handlers.
- Preserve project-root-anchored database paths and short-lived connection handling.

### 7.5 Scheduling

- Use a simple local scheduler or Windows Task Scheduler for reminders and safe maintenance.
- Ensure jobs are idempotent.
- Persist execution history and last-run state.
- Do not use Vercel Cron for the local-first phase.
- Do not schedule scraping or external message sending.

## 8. Job workflow state model

Each job should have independently recorded processing stages, for example:

1. `RECEIVED`
2. `EXTRACTED`
3. `DEDUPLICATION_REVIEW` or `READY`
4. `SPONSOR_CHECKED`
5. `SALARY_CHECKED`
6. `MATCH_SCORED`
7. `READY_FOR_USER_REVIEW`
8. `SHORTLISTED`
9. `DOCUMENTS_GENERATED`
10. `APPLIED` or `DISCARDED`

Failures should be represented explicitly with stage, error category, retryability, and timestamp. A job may be held at `REVIEW_REQUIRED` when required information is missing.

Taking back `APPLIED` or `DISCARDED` (FR-09) returns a job to `DOCUMENTS_GENERATED` if it has generated documents, otherwise to `READY_FOR_USER_REVIEW`, or to `REVIEW_REQUIRED` while a field still needs the user.

The state model must not imply that a job is legally eligible merely because it passed one check.

## 9. User interface standard

### 9.1 Visual direction
- Dark-first, professional, minimal interface.
- Balanced information density: show useful job information without making tables cramped.
- Neutral charcoal/slate surfaces with restrained blue accent.
- Green, amber, and red for meaningful statuses, always accompanied by text.
- Clean sans-serif typography and consistent hierarchy.
- Lucide icons; avoid decorative emoji iconography.
- Minimal shadows and animation; avoid gratuitous gradients and glass effects.

### 9.2 Navigation
Initial sections:
- Dashboard
- Job Intake
- Job Review / Pipeline
- Sponsor & Salary Checks
- CV & Documents
- Applications
- Roadmap
- Settings

Do not add unrelated portfolio-site sections or features to this application.

### 9.3 Core interaction rules
- Every action has clear feedback.
- Confirm destructive actions.
- Keep user in control of external actions.
- Show evidence and reasons behind sponsor, salary, and match outcomes.
- Provide useful empty, loading, success, and error states.
- Use compact sortable tables for job lists, with expandable details where needed.
- Make manual review status unmistakable.

### 9.4 Design governance
Create and maintain:
- `PRODUCT.md` — product goals, user, and workflow boundaries.
- `SPEC.md` — this product and engineering specification.
- `DESIGN.md` — visual identity and design principles.
- `UI_STANDARDS.md` — implementation/accessibility rules.
- `DESIGN_TOKENS.md` — colors, typography, spacing, radii, borders.
- `COMPONENTS.md` — shared component behavior and variants.

Use Apple Human Interface Guidelines as a source of general clarity/accessibility principles, UI UX Pro Max as a design-pattern reference, and Impeccable as a critique/audit workflow. Do not copy a sample repository's visual identity wholesale.

## 10. Job-source and Firecrawl policy

Firecrawl is not a required V1 dependency.

The existing V1 product scope deliberately uses user-supplied job descriptions because job postings are fragmented across platforms and scraping can create terms-of-service and account-ban risks.

Therefore:
- Do not replace Firecrawl with another broad scraping service.
- Do not build a stealth scraper or bypass access controls.
- Start with paste-text and spreadsheet import.
- Keep the original job URL as a reference for the user.
- Consider official APIs, public feeds, or employer-provided data sources only when their terms permit the intended use.
- Any future connector must be isolated behind a source adapter, rate-limited, observable, and disabled by default until reviewed.
- No source connector may submit applications or send messages.

This is the primary V1 cost-control decision: remove paid crawling from the critical path rather than paying for a cheaper crawler that recreates the same fragility.

## 11. Migration and implementation plan

Implement in small, reversible phases. Every phase ends with a check.

### Phase 0 — Baseline and safety
- Combine the complementary source snapshots into one working tree.
- Read project instructions and current V1 scope.
- Inventory modules, entry points, dependencies, tests, and all four database paths.
- Back up existing database files and generated documents.
- Verify `.gitignore` protects secrets, databases, and generated documents.
- Run the existing test suite and record the baseline.

**Exit check:** clean source inventory, verified backups, baseline test result, no data changes.

### Phase 1 — Backend foundation
- Add FastAPI app and health/configuration endpoints.
- Introduce a service layer around existing domain functions.
- Keep existing CLI and MCP entry points working.
- Add API tests using temporary SQLite databases.

**Exit check:** API starts locally; health endpoint works; service tests pass; existing tests still pass.

### Phase 2 — LLM abstraction and Ollama
- Introduce provider interface.
- Implement Ollama adapter.
- Move Gemini-specific assumptions out of domain workflows.
- Add structured output validation, timeouts, error handling, and prompt/model metadata.
- Verify the exact installed Qwen model tag before setting the default.

**Exit check:** a local test prompt and one representative structured extraction work through Ollama; offline/unavailable-model behavior is clear; tests pass.

### Phase 3 — Next.js foundation
- Create Next.js + TypeScript frontend.
- Apply the agreed dark-first design tokens and shared components.
- Connect to FastAPI.
- Build navigation, dashboard shell, and settings.

**Exit check:** frontend and backend run locally together; health status is visible; no business logic is duplicated in the frontend.

### Phase 4 — Core job workflow
- Implement paste-text intake.
- Implement extraction, deduplication review, sponsor check, salary/SOC check, and match scoring.
- Show evidence, assumptions, and unresolved fields.
- Add job-digest spreadsheet import.

**Exit check:** representative jobs move through the pipeline; duplicates are handled safely; uncertain cases remain uncertain; imported source values are preserved.

### Phase 5 — Documents and application tracking
- Migrate CV/cover-letter/outreach generation.
- Add generated-document history and hash-based caching.
- Implement Applied/Discard actions and day 3/7/14 reminders.
- Migrate roadmap views and actions.

**Exit check:** document outputs are valid; repeat generation uses cache when inputs are unchanged; reminders are not duplicated; no external action is sent.

### Phase 6 — Local packaging and acceptance
- Add one documented startup command or Windows launcher.
- Add backup/restore instructions.
- Test restart behavior, missing Ollama, empty input, malformed import, duplicate jobs, and database locking.
- Perform UI accessibility and responsive checks.
- Document known limitations.

**Exit check:** the user can start the application locally and complete the end-to-end workflow without Streamlit.

### Phase 7 — Future Vercel assessment (not part of V1 build)
Only after local acceptance:
- Decide which parts, if any, should be hosted.
- Replace local-only storage only if cloud use is approved.
- Decide where inference runs; local Ollama is not automatically available to a hosted frontend.
- Review secrets, access control, data privacy, persistent storage, background jobs, and operating cost.
- Do not deploy private profile/job data without explicit user approval.

## 12. Testing and quality gates

- Use `pytest` and temporary SQLite databases for database/service tests.
- Mock LLM calls in unit tests; test provider request shape and schema validation.
- Add representative fixtures for:
  - direct employer with confirmed sponsor match;
  - fuzzy employer match;
  - agency post with redacted client;
  - licensed sponsor but role-specific sponsorship uncertainty;
  - salary below threshold;
  - missing salary or working hours;
  - ambiguous SOC mapping;
  - duplicate job URL and duplicate company/role;
  - malformed spreadsheet row;
  - LLM malformed JSON / timeout / unavailable Ollama;
  - empty and unusually long job descriptions.
- Preserve the existing convention of one test file per module where practical.
- Run the full test suite after each migration phase.
- Do not report a phase complete based only on code inspection; run the relevant tests/build.
- Add formatting/lint/type-check tooling only as a deliberate, separately verified change.

## 13. Security and human-approval boundaries

The following always require a deliberate user action:
- applying/submitting a job application;
- sending an email, LinkedIn message, or recruiter communication;
- publishing or deploying the application;
- connecting external accounts;
- deleting or overwriting user data;
- changing or exporting private profile data to a hosted service.

The application may prepare drafts and open the original job URL, but the user performs the final external action.

## 14. Acceptance criteria

V1 is accepted when all of the following are true:

1. The application starts locally on Windows using documented steps.
2. Next.js communicates with FastAPI over localhost.
3. The backend uses the existing Python domain logic rather than reimplementing it.
4. The four SQLite databases remain separate and existing data is preserved.
5. Sponsor register import and matching work, including fuzzy and unverified cases.
6. Salary is shown exactly as posted (never invented); the separate threshold calculator exposes its sources, assumptions, and uncertainty (see FR-05).
7. Job intake works from pasted text and the supplied digest spreadsheet format.
8. Duplicate jobs are detected and surfaced for review.
9. Match scores and explanations are available and imported scores remain separate.
10. CV, cover-letter, and outreach drafts can be generated through local Ollama/Qwen.
11. Generated documents are stored locally and can be reviewed before use.
12. Application tracking, undo of either decision, and day 3/7/14 reminders work without sending messages.
13. Existing MCP tools continue to work.
14. No automatic application submission, message sending, or prohibited scraping exists.
15. Tests pass and the documented failure cases are handled.
16. Vercel deployment remains deferred.

## 15. Assumptions and defaults (chosen to avoid blocking implementation)

These defaults are intentional and can be revisited only when real evidence requires it:

| Decision | Default |
|---|---|
| Product shape | Single-user local application |
| Frontend | Next.js + TypeScript |
| Backend | Python + FastAPI |
| Styling | Tailwind CSS with shared design tokens |
| Component foundation | shadcn/ui-compatible components |
| Icons | Lucide |
| Local AI | Ollama with the user's installed Qwen model |
| LLM architecture | Provider interface; Ollama is the V1 default |
| Database | Keep four existing SQLite databases separate |
| Job intake | Paste text first; XLSX/CSV import also supported |
| Job discovery | No general-purpose scraping in V1 |
| Firecrawl | Remove from the required runtime path |
| Workflow | Linear Python orchestration |
| Agent framework | None in V1 |
| Scheduling | Local scheduler / Windows Task Scheduler |
| Document output | DOCX via python-docx |
| UI style | Dark-first, minimal professional, balanced density |
| Local network | Bind to localhost |
| Cloud deployment | Defer Vercel until local acceptance |
| External actions | Human approval and execution only |

No further product decision is required to begin Phase 0 and Phase 1.

## 16. Open implementation questions (not blockers)

These are implementation-time checks, not questions that need to be answered before starting:

- Exact installed Ollama Qwen model tag and available hardware capacity.
- Exact local paths of the four SQLite databases and generated-document folders.
- Current versions of Node.js, package manager, Python, and `uv`.
- Whether the existing repository working tree is clean and which ZIP snapshot is the authoritative combined baseline.
- Exact spreadsheet variations beyond the supplied 12-column digest.
- Current official GOV.UK salary/going-rate data version at the time each check runs.

Resolve these by inspecting the local environment and existing code; do not ask the user to decide unless an actual destructive or external action is required.

---

## Appendix A — Reference documents

- `project-context.md`: existing technology, code conventions, testing rules, MCP implementation, database boundaries, and critical constraints.
- `v1-scope.md`: product purpose, core loop, explicit exclusions, data sources, and risk boundaries.
- `CONTEXT.md`: portfolio-site facts only; **not** requirements for this job-acquisition application.
- `SKILL.md`: development playbook for planning, incremental implementation, verification, and reporting.
- `UK_Job_Digest_2026-11-27.xlsx`: example imported job digest and its 12-column schema.

## Appendix B — Source-of-truth precedence

If project notes conflict:
1. This specification governs the new unified application's agreed architecture and migration plan.
2. `v1-scope.md` governs product behavior and safety boundaries unless this specification explicitly updates a technical implementation detail.
3. `project-context.md` governs existing-code facts and conventions until code inspection proves they have changed.
4. The spreadsheet is input data, not an authority for sponsor or salary eligibility.
5. `CONTEXT.md` is for the separate portfolio website and must not be used to expand this product's scope.
6. `SKILL.md` governs the development process, not product features.
