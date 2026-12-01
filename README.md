# AI Sponsorship Job Acquisition Platform

A personal, single-user tool for running a UK Skilled Worker sponsorship job search.
It optimizes for **interview rate**, not application count: every step is either
reading public government data or generating a draft — nothing is sent, applied,
or messaged automatically. Every risky action stays a human click.

**Run the app:** `.\start.ps1` (or `start.bat`), then open http://127.0.0.1:3000. See [`docs/LOCAL_APP.md`](docs/LOCAL_APP.md) for startup, backup/restore and known limitations. The architecture is in [`SPEC.md`](SPEC.md).

Full scope and design rationale: [`docs/v1-scope.md`](docs/v1-scope.md).

## What it does

1. **Sponsor register ingestion** — imports the UK gov.uk sponsor register CSV into a local lookup table, normalizing company names (trading names, `LTD`/`LIMITED` suffixes) so job-posting names match reliably.
2. **Job intake** — paste a raw job posting in; a local model (Ollama) extracts structured fields (title, company, agency vs. direct employer, salary as the posting words it).
3. **Sponsor status check** — looks the employer up against the register. Never guesses: an agency posting with a redacted client returns "can't verify," not a false negative.
4. **Salary** — shown exactly as the posting states it; left blank when the posting has none. No threshold is guessed.
5. **Match scoring** — scores the posting against the CV you uploaded on the Profile page as a go/no-go gate before spending effort tailoring.
6. **Resume & cover letter tailoring** — generates a tailored resume (Word and PDF, your formatting kept) and a cover letter (Word and PDF) per job, cached on content hash.
7. **Cold outreach drafting** — drafts channel-length-aware outreach messages (LinkedIn note vs. email) for you to review and send yourself.
8. **Application tracker** — tracks each (company, role) pair through Applied/Discard, with day 3/7/14 follow-up reminders (never auto-sent).
9. **Goal/roadmap planner** — tracks a phased prep plan against a fixed sponsorship deadline.

## Setup

Requires [`uv`](https://docs.astral.sh/uv/) and Python ≥3.10.

```bash
uv sync
```

Copy `.env.example` to `.env` to change settings (local model, timeouts, folders). Tailored resumes, cover letters and company details are written to `data/tailored cv/` by default; set `GENERATED_CV_DIR` to move them.

## Running the app

```powershell
.\start.ps1
```

This starts the API and the Next.js interface and opens http://127.0.0.1:3000: upload your CV on **Profile**, paste or import jobs on **Jobs**, and see what you applied to (with the tailored files) under **Recently applied**. Details: [`docs/LOCAL_APP.md`](docs/LOCAL_APP.md).

### PDF export (optional)

PDF export of tailored documents (CLI only) shells out to a headless LibreOffice
(`soffice`), so that the original `.docx` formatting is rendered faithfully rather
than reinterpreted through a lossier docx→HTML→PDF path. Install LibreOffice and
either put `soffice` on `PATH` or point `SOFFICE_PATH` at the executable; on
Windows the standard winget install location is detected automatically. Everything
else in the app works without it — only PDF export raises `PdfConversionError`.

### No deployment target

This runs locally only. There is no hosting config or Dockerfile, and
`data/*.db` is the single durable copy of your data — it is gitignored and not
backed up anywhere, so copy it aside before anything destructive.

CI (GitHub Actions, `.github/workflows/test.yml`) runs the tests on every push
and pull request to `master`; it never touches your data.

A Streamlit Community Cloud deployment backed by [Turso](https://turso.tech)
existed between 2026-07 and 2026-08 and was removed along with all of its
supporting code; see `_bmad-output/specs/spec-retire-cloud-deployment/`. Cloud's
filesystem is ephemeral, so restoring a deployment would mean re-solving
persistence, not just re-adding a `requirements.txt`.

## CLI tools

Each domain area also has a standalone CLI, useful for one-off tasks (e.g. re-importing the register) without opening the UI:

```bash
# Sponsor register
uv run python -m register.cli ingest          # download + load the latest register
uv run python -m register.cli lookup "Acme Ltd"

# Jobs pipeline
uv run python -m jobs.cli intake              # paste a job posting in from the terminal
uv run python -m jobs.cli list                # list tracked jobs
uv run python -m jobs.cli due                 # show jobs with an overdue follow-up reminder

# Resume/profile
uv run python -m resume.cli add               # paste your resume in, extract a structured profile
uv run python -m resume.cli show

# Roadmap
uv run python -m roadmap.cli init             # set your goal deadline + seed the milestone plan
uv run python -m roadmap.cli status
```

Run `uv run python -m <module>.cli --help` for the full command list of any of the four.

## MCP integration

`src/mcp_server/` exposes four read/write operations from the pipeline as MCP
(Model Context Protocol) tools, so an MCP client (Claude Desktop, Claude Code)
can query and update your job search conversationally instead of through the
UI. It's a thin wrapper only — no business logic lives here, and no LangGraph
or agent orchestration is involved.

| Tool | Wraps | Purpose |
|---|---|---|
| `check_sponsor` | `jobs.sponsor_check` + `register.db` | Look up whether a company is a licensed UK sponsor |
| `check_salary_threshold` | `jobs.salary_check` | Check a stated salary against the Skilled Worker minimum for a role |
| `track_application` | `jobs.db` | Mark a tracked job `applied` or `discarded` |
| `list_applications` | `jobs.db` + `jobs.tracker` | List applied jobs, optionally filtered to those with a due follow-up reminder |

**To register it with Claude Desktop**, add this to `claude_desktop_config.json`
(Settings → Developer, or directly at `%APPDATA%\Claude\claude_desktop_config.json`
on Windows) and restart the app:

```json
{
  "mcpServers": {
    "sponsorship-job-platform": {
      "command": "uv",
      "args": [
        "run",
        "--directory",
        "C:\\path\\to\\AI Sponsorship Job Acquisition Platform",
        "python",
        "-m",
        "mcp_server.server"
      ]
    }
  }
}
```

To run/verify the server standalone (e.g. for the [MCP Inspector](https://modelcontextprotocol.io/docs/tools/inspector) or any other MCP client):

```bash
uv run python -m mcp_server.server
```

## Testing

```bash
uv run pytest
```

## Project structure

```
src/
  register/   sponsor register ingestion, normalization, lookup
  jobs/       job intake, sponsor/salary checks, match scoring, tailoring, outreach, tracker
  resume/     resume/profile storage and structured extraction
  roadmap/    goal/milestone planner
  mcp_server/ MCP tool wrappers over the pipeline (for Claude Desktop/Code)
  services/   workflow layer used by the API (intake, documents, profile)
  api/        FastAPI app (127.0.0.1:8000)
  llm_provider/ local-model (Ollama) abstraction
frontend/     Next.js interface (127.0.0.1:3000)
tests/        one test file per module
data/         local SQLite state and tailored output (gitignored — sponsors.db, jobs.db, profile.db, roadmap.db, tailored cv/)
cv/           your base resume (gitignored — personal content)
docs/         v1-scope.md, the source of truth for scope/design decisions
```

See [`_bmad-output/project-context.md`](_bmad-output/project-context.md) for the
full set of implementation rules, conventions, and known gotchas — read that
file before making non-trivial changes to this codebase.

## Design principles

- No scraping, no automated job applications, no automated outreach sending — every risky action is a manual click, by design (see `docs/v1-scope.md` risk notes).
- 4 independent SQLite databases, one per domain area — this is intentional, not fragmentation to fix.
- Not a multi-tenant platform, not a multi-agent system — a linear pipeline built for one person's job search.
