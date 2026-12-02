---
project_name: 'AI Sponsorship Job Acquisition Platform'
user_name: 'Owner'
date: '2026-12-01'
sections_completed: ['technology_stack', 'language_rules', 'framework_rules', 'testing_rules', 'quality_rules', 'workflow_rules', 'anti_patterns']
status: 'complete'
rule_count: 74
optimized_for_llm: true
basis: 'SPEC.md (architecture, Appendix B precedence) + code inspection on master @ 952f79b (528 pytest + 48 browser tests passing; CI green)'
---

# Project Context for AI Agents

_This file contains critical rules and patterns that AI agents must follow when implementing code in this project. Focus on unobvious details that agents might otherwise miss. `SPEC.md` governs architecture and scope; this file records what the code actually does._

---

## Technology Stack & Versions

Local-first, single-user modular monolith on Windows (SPEC §7.1). Everything binds to 127.0.0.1.

**Backend** (Python >=3.10, `uv` + hatchling, `uv.lock` committed; dev machine runs 3.13/3.14)
- FastAPI >=0.162.5 + `uvicorn[standard]`, `httpx`, `pydantic>=2` (LLM response schemas via `.model_json_schema()`), `python-docx`, `python-dotenv`, `truststore`.
- Raw `sqlite3`, no ORM. Four independent DBs, never merged (SPEC §7.3): `sponsors.db`, `jobs.db`, `profile.db`, `roadmap.db`.
- LibreOffice (`soffice`) is a system dependency for DOCX -> PDF only; its absence is a warning, not an error.
- Extras: `xlsx` (`openpyxl`, needed for .xlsx digest import); `dev`: `pytest>=8`, `httpx`, `openpyxl`.
- Security updates: fix dependency alerts with `uv lock --upgrade-package <name>`, then run the tests. Hold `mcp` below 3 (`mcp>=2.3.0,<3`); a bare `uv lock --upgrade` crosses major versions.

**LLM** - `LLMProvider` Protocol in `src/llm_provider`; `OllamaProvider` is the V1 default (SPEC §7.2). Settings via `.env`:
`OLLAMA_MODEL` (default `qwen-job-agent:latest`), optional `OLLAMA_DOCS_MODEL` (faster model for the two document-writing calls), `OLLAMA_NUM_CTX`, `OLLAMA_KEEP_ALIVE`, `OLLAMA_TIMEOUT_S`, `OLLAMA_DOCS_TIMEOUT_S`.
Gemini survives only as a legacy `client=` path in `src/jobs/*` and `resume/extract.py` (and the old CLI tailoring command); the app never uses it.
- **Prompt-version constants (`extract-v3`, `match-v1`, `cover-v2`, `docx-edits-v5`, `profile-v2`, ...) feed the document cache key. Bump the constant whenever you change a prompt.**

**Frontend** (`frontend/`) - Next.js ^16.4 (App Router), React ^19.3, TypeScript ^5.9 (`strict`), Tailwind ^4.3, `lucide-react`, `clsx` + `tailwind-merge`. No ESLint/Prettier. `/api/*` is proxied to FastAPI through Next rewrites (`API_ORIGIN`, default `http://127.0.0.1:8000`).

**MCP** - `mcp>=2.3.0,<3` (2.x: the server class is `MCPServer`, imported from `mcp.server.mcpserver`; client result fields are snake_case, e.g. `is_error`). `src/mcp_server/tools.py` imports nothing from `mcp`; only `server.py` does. Four tools (SPEC §7.4): `check_sponsor`, `check_salary_threshold`, `track_application`, `list_applications`. Undo is not one of them (see Don't-Miss).

**Quality gate** - no linter and no Python type checker; the tests are the gate. Python: `uv run --extra dev python -m pytest tests` (513 pass). Frontend: `npx tsc --noEmit`, `npm run build`, and the Playwright browser suite in `frontend/e2e` (`npm run test:e2e` from `frontend/`, 48 tests in two projects - `chrome`, then `imports`, which adds data - no Ollama needed; see `frontend/e2e/README.md`).
**CI** - `.github/workflows/test.yml` (GitHub Actions, ubuntu) runs pytest, `tsc` and the Playwright suite on every push and pull request to `master`, plus a weekly burn-in that repeats the browser suite; the **CI gate** job is the one status to require. It needs no secrets. The Python job installs LibreOffice because two tests render real PDFs and `tests/test_pdf_export.py` fails by design when `CI` is set and `soffice` is missing. Keep `UV_LOCKED` on (a stale `uv.lock` must fail CI, not re-resolve). Open a PR and read its run before merging.

**Run** - `.\start.ps1` (API :8000, UI :3000). Ollama is optional at startup.

## Critical Implementation Rules

### Language-Specific Rules

**Python**
- `from __future__ import annotations` in every module; imports are absolute (`from jobs.db import ...`, never `src.`-prefixed).
- **Always run through `uv run`** (`uv run --extra dev python -m pytest tests`); bare `python` lacks FastAPI and may not resolve `src/`. Do not use `uv run --python <ver>` here: it tries to rebuild `.venv` and fails with "Access is denied" while the app runs.
- Timestamps are `datetime.now(timezone.utc).isoformat()`; never naive `datetime.now()`.
- Domain verdicts and stages are module-level string constants (`CONFIRMED`, `NOT_FOUND`, `SALARY_CHECKED`, `REVIEW_REQUIRED`, ...), not enums.
- User-correctable or retryable failures raise `IntakeError(message, category=..., retryable=...)`; `src/api/app.py::_translate` maps category -> status (`invalid_input` 422, `missing_profile` 409, `llm_unavailable` 503, `missing_dependency` 501, `length_exceeded` 502, `storage` 500). New categories need an entry there.
- LLM failures surface from the domain layer as `SystemExit`; the service layer catches it and re-raises as `IntakeError(category="llm_unavailable", retryable=True)`.
- Every module opens with a docstring explaining **why** it exists. Snake_case; private helpers `_x`; CLI handlers `_cmd_<name>`. Match the `X | None` vs `Optional[X]` style of the file you edit.

**TypeScript**
- `strict` is on; no `any`. Use the `@/` alias for `src/`. Pages that use hooks start with `"use client"`.
- Backend shapes live in `frontend/src/lib/api.ts` (`JobRow`, `JobDetail`, ...). Change the type there when an API payload changes; do not redeclare shapes in components.

### Framework-Specific Rules

**Layering (SPEC §7.2) - do not blur it**
- UI -> `src/api/app.py` (thin: validation, error mapping) -> `src/services/*` (workflow orchestration) -> domain modules (`jobs`, `register`, `resume`, `roadmap`). The UI never touches a DB or the model; the API holds no workflow logic; domain code never knows about HTTP. Services wrap existing domain functions; do not reimplement them.
- New endpoint = service function + route + `api.ts` method + test. Routes live inside `create_app(settings)`.
- `Settings.for_directory(tmp_path)` builds an isolated environment (all four DBs, resume dir, output dir); use it in every test and never construct paths by hand.
- Each service call opens and closes its own SQLite connection (`finally: conn.close()`); never hold one across requests. WAL + `busy_timeout`; a locked DB becomes a retryable 503 `database_busy`.
- Entry points load `.env` themselves: `src/api/__main__.py`, `jobs/cli.py`, `resume/cli.py`, `mcp_server/server.py` each call `load_dotenv()`. **A new entry point must too**, or `OLLAMA_*` settings are silently ignored.

**LLM provider**
- Call the model only through `LLMProvider.generate_structured(system, prompt, schema, prompt_version, max_tokens=None)`. Keep `max_tokens` small and explicit (cover letter 400; default 2048); an unbounded call can run for minutes.
- Speed on this 6 GB GPU comes from generating less (one ~170-word cover letter + one targeted-rewrites call), a small prompt (posting capped at 2,500 chars), and a model that fits the GPU - not from retrying. Do not reintroduce whole-resume generation.
- A resume rewrite longer than its original is retried once, then dropped with a warning; never apply it.

**Documents**
- Output goes to `data/tailored cv/<company>-<role>-job<id>/<hash10>/` with `company_details.md` and `job_posting.txt` beside it. Cache key = sha256 of resume text, template hash, job text, company, prompt versions and model. Every generation is a history row in `generated_documents`; downloads are restricted to the output directory.
- Resume/cover letter are produced as `.docx` (editable) and `.pdf` (LibreOffice). `resume_ats_txt` exists only as a fallback when PDF conversion fails.

**Next.js / React**
- Data loading uses the `useApi(fn)` hook; pass a `useCallback`-stable `fn` or it reloads every render. Browser code calls only `/api/*` (same origin) through `api.ts`.
- **Long model calls (CV read, intake, document generation) need `experimental.proxyTimeout` in `next.config.ts`** (set to 15 min); without it the proxy drops the request with "socket hang up" while the API keeps working.
- A job at `SALARY_CHECKED` with no stage error is mid-scoring, not failed; the job page polls (3 s, gives up at 5 min). Do not show "no profile / model unavailable" for that state.
- Shared UI lives in `components/ui` (`Button` variants, `Badge`, `Callout`, `Card`, `Field`, `PageHeader`, `EmptyState`/`ErrorState` in `state.tsx`). One primary action per screen: on a job, Generate is primary until the job is decided, then the Application card leads and Generate is secondary; "I applied" is secondary while the sponsor result is unresolved. Use token classes (`bg-card`, `text-muted-foreground`), never raw hex; follow `DESIGN.md`, `DESIGN_TOKENS.md`, `UI_STANDARDS.md`, `COMPONENTS.md`.
- **Layout adapts to container width, not the viewport**: `@container` with `@4xl` / `@max-4xl`. The Jobs list stacks below 56rem of *list* width (with the sidebar showing, a ~900px window leaves ~600px). When you override a table's `display`, keep explicit `role`s (`table`/`rowgroup`/`row`/`cell`); the hidden header row means each stacked cell carries an `sr-only @4xl:hidden` column label, and the caption has one span per layout.
- Design system: `DESIGN.md` ("The Honest Ledger") plus sidecar `.impeccable/design.json`. Named rules: One Blue, Quiet Negative, Dashed Doubt, 13px Floor, Flat. Cards, buttons and inputs all use `rounded-lg` (10px).

### Testing Rules

- Run the **full** suite after every change and report the real result; do not mark work done from code reading (SPEC §12).
- One test file per module, named for it; test names are long behaviour sentences. Cite the real scenario that motivated a test in a comment.
- DB tests use real SQLite in `tmp_path`; never touch `data/*.db`.
- LLM tests inject a `FakeProvider` (has `model` and `generate_structured(..., max_tokens=None)`), count `calls`, and assert request shape and schema validation. New provider-calling functions must accept `provider=` so they stay injectable.
- `tests/test_documents_workflow.py` stubs `convert_docx_to_pdf` with an autouse fixture (`fake_pdf`) - LibreOffice is slow and optional. Override it to test the failure path.
- **Browser tests** (`frontend/e2e`, Playwright, installed Chrome): select by role/label, not `data-testid`; they run on ports 3100/8100 against a seeded throwaway folder (`APP_DATA_DIR=.e2e-data`, built by `e2e/support/seed.py`), never the real `data/`. Seeded values live in `e2e/support/seed-data.json`, shared by `seed.py` and the specs. Tests that mutate data use their own seeded job or restore it in `afterEach`; retries are off. Each test must pass when run alone. Stop the earlier run before starting another (ports).
- Jobs-list links are doubly named: the title link and an `Open <title>` link both match a title substring. Locate by title with `getByRole("link", { name: title, exact: true })`.
- Tab titles come from route `metadata` (route `layout.tsx` files); a client-side `document.title` assignment does not stick in Next. The root layout's title template does not apply to `app/page.tsx` itself.
- Test absent/uncertain cases as first-class: redacted employer, missing salary, no profile, malformed LLM output, Ollama down, duplicate job, locked DB.
- API tests use `fastapi.testclient.TestClient(create_app(settings))` with a `tmp_path` `Settings`; test the HTTP contract (status, `detail.category`, `retryable`), not just the service call.
- No coverage tool or threshold; "every module has a test file" is the bar.

### Code Quality & Style Rules

- No linter or formatter: match the surrounding file by eye; do not reformat unrelated code. Adding tooling is a separate, deliberate change (SPEC §12).
- One package per domain under `src/` (`register`, `jobs`, `resume`, `roadmap`), plus `services`, `api`, `llm_provider`, `llm_errors`, `mcp_server`. New packages must be added to `[tool.hatch.build.targets.wheel] packages` in `pyproject.toml`.
- `jobs/db.py::_ensure_columns()` is the migration shim for `jobs.db`; add new `jobs` columns there (and to `_PIPELINE_FIELDS` if the pipeline writes them). Never drop or rewrite existing data (SPEC §2.8).
- Component files are kebab-case (`job-actions.tsx`), exports PascalCase. Status is text **plus** an icon; colour is never the only cue (SPEC NFR-05).
- Keep the 12-column digest import, and keep imported values in `imported_*` columns (see Don't-Miss).
- Design governance docs (`PRODUCT.md`, `DESIGN.md`, `DESIGN_TOKENS.md`, `UI_STANDARDS.md`, `COMPONENTS.md`) are maintained: update them when a token, component or standard changes.

### Development Workflow Rules

- Default branch `master`. Use a feature branch, push it, open a PR with `gh pr create`, and merge with a regular merge commit. Direct commits to `master` are allowed only when the owner asks for them in the same message; never force-push.
- Commit messages end with the `Co-Authored-By` trailer; PR bodies end with the "Generated with Claude Code" line. PR descriptions state what was verified and, explicitly, what was **not** covered.
- **Do not commit** `frontend/tsconfig.tsbuildinfo` (tracked but regenerated by every build; `git restore` it before switching branches) or `_bmad-output/job-digests/`.
- `.gitignore` must keep covering `.env`, `data/*.db*`, `data/tailored cv/`, `cv/`, `backups/`, `frontend/.next/`, `frontend/node_modules/`. Re-check it whenever a new local-state or secret file appears.
- **`.venv` lock**: VS Code's isort language server runs on `.venv\Scripts\python.exe` and respawns, so deleting `.venv` or `uv sync` can fail with "Access is denied". Close VS Code (or kill that process in the same command) first. After pulling a `uv.lock` change, run `uv sync --extra dev`.
- **Launcher**: `start.ps1` stops the API when the UI exits. To restart anything, stop both ports (3000, 8000) and rerun `start.ps1`; stopping only the UI leaves the app returning 500s.
- Under Git Bash, `/tmp` resolves to `E:\tmp` (a stray folder). Use the session scratchpad for temporary files.
- Back up the four DBs before any migration; `data/*.db` is gitignored and has exactly one copy on this machine (backups use the SQLite backup API; see `docs/LOCAL_APP.md`).
- Phase 7 (Vercel assessment) is deferred; do not start hosting, deploy, or send private data anywhere without explicit approval (SPEC §13).

### Critical Don't-Miss Rules

**Human control and scope (SPEC §3.2, §13)**
- Nothing is applied, sent, emailed or messaged automatically. Outputs are drafts. "I applied" only records the fact and starts day 3/7/14 reminders.
- No scraping, no URL fetching, no LinkedIn discovery. URLs are stored as references; jobs come only from pasted text or imported digests. No agent frameworks (LangGraph etc.); the workflow is a linear Python pipeline.
- Do not add auto-send, auto-apply, a vector DB, or Firecrawl to the runtime path.

**Uncertainty (SPEC §2.5)**
- Uncertain stays uncertain: no profile -> match score stays NULL; an unnamed or agency-redacted employer is `CANNOT_VERIFY`; never guess a client, employer, salary or date.
- A register match means the organisation holds a licence, not that this role will be sponsored. Not legal advice; do not imply a visa outcome.
- **What the advert says about sponsorship** (`jobs/sponsorship_statement.py`) is a fixed phrase list run over `raw_text` on every read, never stored and never a model call: `refused`, or `right_to_work` (only when nothing offers sponsorship). Always shown with the quoted sentence, beside the register result; it blocks nothing and does not change stage, unresolved items or the verdict. For a digest import the posting text is the sheet row, notes included, and the page says so. When a real advert is missed or wrongly flagged, add its sentence to `tests/test_sponsorship_statement.py` first.
- **Salary is copied verbatim from the posting (any currency) and left blank if absent** (owner decision, overrides SPEC FR-05 for the workflow). The SOC threshold table is no longer applied; `salary_check.py` and the MCP `check_salary_threshold` tool remain but must not be wired back into the pipeline without being asked.
- **Deleting a job** (`services.documents.delete_job_application`, `POST /api/jobs/{id}/delete`, web app only, never an MCP tool) is permanent and removes the job, its `generated_documents` / `outreach_messages` / `contacts` rows and its files (only folders directly in `generated_dir` named `*-job<id>` and `outreach/job<id>-*`, found by name as well as from document rows, never a file named by a stored path and nothing outside it). One write lock (`BEGIN IMMEDIATE`) is taken first and held to the end, so nothing can change the job (marked applied, a document generated) between the check and the delete; then the files go (a file that cannot be removed, for example open in Word, rolls back with the database untouched and a retry completes it; a read-only flag is cleared first), then the rows are deleted and a `mcp_audit_log` row with `action = 'delete'` plus company, title and applied status/date (never posting or document text). An applied job needs its company (or title) typed as `confirm_text`, enforced by the API. Never use `jobs.db.delete_job` for this: it removes the job row only, there is no cascade, and SQLite reuses ids, so leftovers would attach to the next job.
- **Sponsor override** (`confirmed` / `not_applicable`, with note and timestamp) is stored separately from the register verdict, shown next to it, survives re-runs, and never blocks applying or generating documents.
- Imported digest values (match %, sponsor status, notes) live in `imported_*` columns and never overwrite the platform's own results.
- Tailoring never invents skills, metrics or claims: unsupported requirements are reported as gaps. The cover letter must use the profile's own years-of-experience figure.
- **Grounding guard is code, not just prompt** (`src/jobs/grounding.py`): a rewrite that introduces a vocabulary term (tool, language, platform, AI concept) its paragraph did not state and the CV does not support is dropped with a warning, retries included. The evidence is the resume text plus the base template's own text; the parsed profile is a model's reading of that text, so it is not used as support. Tools need their own name as evidence; concepts accept looser evidence ("agents" supports "AI agents") for permitting a rewrite (owner decision), so a loosely shown term is in neither prompt list and the model may use it where a paragraph truly describes that work. It only knows `SKILL_TERMS` and does not check invented numbers or seniority words (owner decision): extend that list when a new invented claim slips through, and never loosen a tool's `evidence` pattern to make a test pass.
- **Ordinary-English words** (React, Rust, Spring, Swift, Spark, Go, Cursor, Sentry, Gemini, Copilot, Chroma, "RAG status", "snowflake schema") match only in their skill spelling: capitalised as written (Go only in a skill position); React/Rust/Spring/Swift/Spark also in any case in a skill list ("Java, Spring, Hibernate") or after "with/using/in/and/or" at the end of a phrase; Cursor/Sentry/Copilot/Gemini/Chroma also in any case in a list or after "with/using"; Go capitalised in those positions and lowercase only in a strict list ("python, go, sql"). Cue words match in any case. Line ends, bullets, dashes and "&" between words read as list separators; hyphens read as spaces. Known false positives (documented, safe direction): a capitalised ordinary word starting a sentence or heading ("Swift delivery ..."), a season after a cue word ("starts in spring."), "Cursor-based pagination". `GROUNDING_VERSION` is a hash of `grounding.py`'s source (line endings ignored) and is part of the document cache key and the stored document version.
- The gap list returned by tailoring comes from `posting_terms` (what the posting names and the CV does not confirm by name; loose evidence never hides a gap), read from the whole posting. The employer's own name is deliberately NOT stripped (owner decision): an employer called Cursor or Snowflake shows as a visible gap rather than hiding a real requirement. The model's gaps are added only where they name nothing the vocabulary knows (`merge_gaps`).
- Rewrite candidates are chosen by `select_rewrite_candidates(paragraphs, posting_text)`: summary always, plus the bullets showing the most of the posting's named skills (document order kept). Any change to selection, prompts or the guard must bump `TARGETED_PROMPT_VERSION` (now `docx-edits-v5`) so cached documents are not reused.
- There is no ATS score in the app. Do not report a keyword-coverage figure as one, and do not raise keyword coverage by claiming skills the CV lacks.

**Data and workflow**
- Jobs have **no DB uniqueness**: duplicate detection is service-level (fingerprint: normalised employer with legal suffix stripped, title, location, canonical URL). A likely duplicate returns `duplicate_review` and stores nothing until the user confirms.
- Every stage failure records stage, category, retryable and timestamp; a failed job is re-runnable (`/rerun`) and re-running recomputes all stages.
- Uploading a CV: the local model extracts the profile **first**, and only then are the file and profile stored; a failure must leave the previous CV untouched. Re-uploading does not re-score existing jobs (Re-run checks does).
- **Undo is web-app only.** `POST /api/applications/{id}/action` accepts `undo`; the MCP `track_application` must keep rejecting it. Undo clears `applied_status`, `applied_at` and the reminder columns and nothing else, and writes an `mcp_audit_log` row (`action="undo"`). The stage afterwards is derived, never remembered (`_stage_after_undo`: documents exist -> `DOCUMENTS_GENERATED`; else `REVIEW_REQUIRED` if `unresolved_fields`, else `READY_FOR_USER_REVIEW`). Undoing a job that is not applied or discarded raises `NothingToUndo` before any write; the route maps it to 409 and it must stay ahead of the generic `ValueError` -> 404 handler.
- The job page's verdict sentence states what is known and unknown from data already on the page; it never rates a job or claims eligibility.
- Never fabricate DB contents in tests or assume `data/*.db` has particular rows.

**Security and privacy (SPEC NFR-03)**
- Bind only to 127.0.0.1; CORS allows local origins only. Secrets stay in `.env` (names documented in `.env.example`, no values). Do not log full resumes or secrets.
- Render links only if the URL is `http(s)`, with `rel="noopener noreferrer"`. Validate uploads (type, size: CV max 5 MB, >=200 chars; digest .csv/.xlsx).
- Do not read, print or send `.env` contents or CV text to any external service.

**Performance**
- Never load or enrich the ~142k-row sponsor register into an LLM; use indexed SQLite lookups only (SPEC NFR-04).
- The model is the bottleneck: a model that spills to the CPU is several times slower. Check `ollama ps` (want ~100% GPU) before blaming the code; other GPU apps change throughput.

---

## Usage Guidelines

**For AI Agents:**
- Read this file before implementing any code in this repo.
- Follow all rules exactly as documented; when in doubt, prefer the more restrictive option.
- Update this file when a new pattern emerges that a future agent would otherwise have to rediscover.

**For Humans:**
- Keep this file lean and focused on agent needs - not a general architecture doc (see `docs/ARCHITECTURE.md`).
- Update when the stack changes or a rule is invalidated; review quarterly and remove rules that become obvious.
- Precedence if sources conflict: `SPEC.md` > `docs/v1-scope.md` > this file (existing-code facts) > everything else (SPEC Appendix B).

Last Updated: 2026-12-01
