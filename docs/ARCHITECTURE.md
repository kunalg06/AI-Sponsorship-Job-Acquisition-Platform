# Architecture: how the current system works

A local-first, single-user **modular monolith**. Everything runs on one machine and binds to
`127.0.0.1`. Nothing is ever sent, submitted or messaged on your behalf; every output is a draft.
Source of truth for requirements: `SPEC.md`. Build approach: `IMPLEMENTATION_APPROACH.md`.
Run instructions: `docs/LOCAL_APP.md`.

## 1. System context

```mermaid
flowchart LR
    U[You in a browser] -->|http://127.0.0.1:3000| FE[Next.js 16 UI<br/>React 19, Tailwind 4]
    FE -->|/api/* rewrite| API[FastAPI service<br/>127.0.0.1:8000]
    API --> SVC[Service layer<br/>src/services]
    SVC --> DOM[Domain logic<br/>src/jobs, src/sponsors,<br/>src/roadmap, src/resume]
    SVC --> LLM[LLMProvider Protocol]
    LLM --> OL[Ollama + Qwen<br/>localhost:11434]
    DOM --> DB[(4 SQLite DBs)]
    SVC --> FS[(Files: resume,<br/>generated documents)]
```

Trust boundary: the only things that leave the process are calls to the local Ollama server.
No job-board scraping, no URL fetching (URLs are stored as references), no email or LinkedIn sending.

## 2. Layers and responsibilities

| Layer | Location | Responsibility |
|---|---|---|
| UI | `frontend/src/app`, `components`, `lib/api.ts` | Pages, typed API client, verdict badges, error and retry display. No business rules. |
| API | `src/api/app.py` | HTTP routes, input validation, error mapping (`IntakeError` category to status code), DB-busy handler. Thin. |
| Services | `src/services/{jobs,documents,settings}.py` | Workflow orchestration: intake, duplicate review, pipeline stages, import, document generation and cache, outreach, reminders, roadmap. |
| Domain | `src/jobs`, `src/register`, `src/roadmap`, `src/resume` | Extraction, sponsor register lookup, match scoring, tailoring, DOCX editing, outreach, SQLite access. |
| LLM | `src/llm_provider` | `LLMProvider` Protocol, `OllamaProvider`, `generate_structured(system, prompt, schema, prompt_version)`, `LLMError` subclasses. |
| Storage | four SQLite files plus folders | See section 4. |

Rule: the UI never touches the DB or the model; the API never contains workflow logic; the domain
code never knows about HTTP.

## 3. Core workflow: job intake to decision

```mermaid
stateDiagram-v2
    [*] --> EXTRACTED: paste posting text
    EXTRACTED --> DEDUPLICATION_REVIEW: likely duplicate found
    DEDUPLICATION_REVIEW --> [*]: stored nothing, you cancel
    DEDUPLICATION_REVIEW --> SPONSOR_CHECKED: you confirm "add anyway"
    EXTRACTED --> SPONSOR_CHECKED: new job
    SPONSOR_CHECKED --> SALARY_CHECKED
    SALARY_CHECKED --> MATCH_SCORED
    MATCH_SCORED --> READY_FOR_USER_REVIEW: all fields resolved
    MATCH_SCORED --> REVIEW_REQUIRED: something uncertain
    REVIEW_REQUIRED --> READY_FOR_USER_REVIEW: you resolve it
    READY_FOR_USER_REVIEW --> DOCUMENTS_GENERATED: generate resume + cover letter
    DOCUMENTS_GENERATED --> APPLIED: "I applied" (you did it yourself)
    READY_FOR_USER_REVIEW --> DISCARDED
    DOCUMENTS_GENERATED --> DISCARDED
    APPLIED --> [*]: day 3 / 7 / 14 reminders
```

Intake sequence:

1. `POST /api/jobs/intake` receives text and an optional URL.
2. One LLM call extracts structured fields (title, company, location, salary, requirements).
3. A fingerprint (normalised company with legal suffix stripped, title, location, canonical URL
   with tracking params dropped) is checked against existing jobs. A likely duplicate returns
   `duplicate_review` and **stores nothing**; you confirm by resubmitting the returned extraction
   (no second LLM call).
4. Sponsor check against the licensed-sponsor register database.
5. Salary: copied from the posting as written (any currency), blank when absent. No threshold table is applied.
6. Match score against your profile (0-100). No profile means the score stays NULL.
7. Every stage failure is recorded with stage, category, retryable flag and timestamp, so a failed
   job can be re-run (`POST /api/jobs/{id}/rerun`) from where it stopped.

### Uncertainty policy

Uncertain stays uncertain. A missing salary stays blank. An unnamed employer is
`cannot_verify`. No profile leaves the score NULL. Imported sheet values (match %, sponsor status,
notes) are kept in separate `imported_*` columns and never overwrite the platform's own results.
A register match shows that a licence exists, not that this role will be sponsored.

## 4. Data stores

| Database | Contents |
|---|---|
| `sponsors` | Licensed-sponsor register snapshot used for employer lookups. |
| `jobs` | Jobs, workflow stage and stage errors, fingerprint, tracker/application status, `generated_documents` history, outreach drafts, imported fields. |
| `profile` | Your parsed CV/profile used for match scoring. |
| `roadmap` | Preparation milestones and their status. |

Files: base resume under `RESUME_DIR`, template DOCX (hashed for cache keys), generated documents
under `GENERATED_CV_DIR`. Downloads are restricted to that output directory.

Operational properties: SQLite in WAL mode with `busy_timeout`; a locked DB returns a retryable
503 `database_busy`. Backups use the SQLite backup API (consistent while running). Jobs are kept
indefinitely unless `JOBS_TTL_DAYS` is set. The database files are git-ignored, so
`backups/` is your only copy.

## 5. Document generation and caching

Two short model calls: a ~170 word cover letter, and a handful of resume paragraph rewrites (only the
summary and experience/project bullets are offered; headings, skills and contact lines never are). A
rewrite longer than its original is never applied. The Word files are converted to PDF with LibreOffice (a plain-text
copy is written only if that fails). About 15 s on a 6 GB GPU with `OLLAMA_DOCS_MODEL=qwen2:7b` (see `docs/LOCAL_APP.md`, Speed).

Drafts are cached on a sha256 of: resume text, template file hash, job text, company, prompt versions
and the model name. Same inputs reuse the stored files; any change regenerates; every generation is kept
as a history row. Files go to `data/tailored cv/<company>-<role>-job<id>/<hash>/`, with
`company_details.md` and `job_posting.txt` beside them. Applied jobs list their latest files under
"Recently applied" (`GET /api/applications/recent`).

### Profile and sponsorship override

`Profile` holds one current CV (`POST /api/profile/resume`): the local model extracts the profile first,
and only then are the file and profile stored, so a failure leaves the previous CV untouched. A job's
sponsorship override (`POST /api/jobs/{id}/sponsor-override`: `confirmed`, `not_applicable`, `clear`) is
stored in its own columns, shown beside the register verdict, survives re-runs, and never blocks applying.

Outreach drafts (LinkedIn note, email) are validated against length limits (LinkedIn 300
characters). Over-length output is rejected, not saved, and retried up to 3 times with feedback on
how far over it was.

## 6. Configuration

Set in `.env` (see `.env.example`): `OLLAMA_HOST`, `OLLAMA_MODEL` (default
`qwen-job-agent:latest`), `OLLAMA_TIMEOUT_S`, `OLLAMA_DOCS_TIMEOUT_S`, `GENERATED_CV_DIR`,
`RESUME_DIR`, `JOBS_TTL_DAYS`, `API_ORIGIN` (frontend proxy target). Read-only view in the
Settings page.

## 7. Error handling contract

| Category | HTTP | Meaning |
|---|---|---|
| `invalid_input` | 422 | Empty, too short, or malformed input |
| `missing_profile` | 409 | Match scoring or documents need a profile first |
| `llm_unavailable` | 503 | Ollama down or timed out; retryable |
| `database_busy` | 503 | Another process holds a write lock; retryable |
| `missing_dependency` | 501 | e.g. `.xlsx` import needs openpyxl |
| `length_exceeded` | 502 | Model output over a hard limit |
| `storage` | 500 | File or DB write failed |

CORS allows only local origins. The UI shows the message, and "you can retry" only when the error
is flagged retryable.

## 8. Process model

`start.ps1` (or `start.bat`) checks `uv`, Node and ports, starts the API, waits for health, starts
the built UI, opens the browser, and stops both on Ctrl+C. Ollama is optional at startup;
screens that need it show a clear message until it is running.

## 9. Known gaps (also in `docs/LOCAL_APP.md`)

- Tailoring uses CV text only (no GitHub project evidence); at most eight paragraphs are reworded.
- CV upload accepts `.docx` and `.txt`; PDF is not read.
- Follow-up reminders have no drafted message.
- The old Streamlit app was removed; the CLI modules remain, and the old CLI tailoring command still uses Gemini.
- Phase 7 (Vercel hosting assessment) is deferred and not part of V1; the architecture would need
  a hosted LLM and a hosted database, since the current design depends on local Ollama and local SQLite.
