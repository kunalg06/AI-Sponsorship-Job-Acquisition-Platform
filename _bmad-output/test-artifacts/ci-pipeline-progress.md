---
stepsCompleted: ['step-01-preflight', 'step-02-generate-pipeline', 'step-03-configure-quality-gates', 'step-04-validate-and-summary']
lastStep: 'step-04-validate-and-summary'
lastSaved: '2026-12-01'
ciPlatform: 'github-actions'
pipelineFile: '.github/workflows/test.yml'
testStackType: 'fullstack'
status: 'generated, not yet run on GitHub'
---

# CI pipeline: AI Sponsorship Job Acquisition Platform

## Preflight (step 1)

- Git repository with a GitHub remote (`kunalg06/AI-Sponsorship-Job-Acquisition-Platform`); no CI existed (`.github/` held only agent and skill folders). Platform: **GitHub Actions**.
- Stack: **fullstack**. Python (pytest via `pyproject.toml`, `uv`, `uv.lock`, `.python-version` = 3.13) and Next.js (Playwright, `playwright.config.ts`).
- Local runs before setup: pytest 513 passed; Playwright 48 passed.
- Environment: Node 24 locally and no `.nvmrc`; the pipeline pins Node 24 (Next 16 needs 20 or newer).

## Pipeline (steps 2 and 3)

`.github/workflows/test.yml`, triggered on push and pull request to `master`, weekly (Sunday 02:00 UTC) and on demand.

| Job | What it does | Notes |
| --- | --- | --- |
| `python` | `uv sync --locked --extra dev`, then `pytest tests` | uv cache keyed on `uv.lock`; JUnit XML uploaded |
| `frontend-typecheck` | `npm ci`, `npx tsc --noEmit` | npm cache keyed on `package-lock.json` |
| `browser` | installs Chrome, runs `npx playwright test` (48 tests, two projects) | The config starts its own stack on ports 3100/8100/11500 with a seeded throwaway folder and a stand-in model server, so no Ollama, no LibreOffice and no secrets. Report and traces uploaded always. |
| `burn-in` | repeats the browser suite (default 3 passes) | Weekly and on demand only; each pass re-seeds, so repeats are independent. Enabled because the stack includes a browser UI. |
| `gate` | fails unless `python`, `frontend-typecheck` and `browser` all succeeded | The one status to require in branch protection. |

Quality gate: any failing test fails CI. There is no allowed-to-fail job and no retry (the mutating browser specs are not retry-safe). This matches the traceability gate (P0 100%, P1 at least 90%), since the P0/P1 requirements are all covered by tests that must pass.

Resilience: the steps that use `apt` (LibreOffice, and Playwright's `--with-deps` Chrome install) set `Acquire::Retries "5"` with 30 s timeouts and are attempted up to three times, then fail explicitly. Added after the docs commit `50907fc` failed twice on `security.ubuntu.com` timeouts (reruns passed); the cause was the Ubuntu mirrors, not the code.

Security: `permissions: contents: read`; no secrets; no `${{ github.event.* }}` interpolated into commands; the only input (`burn-in-count`) reaches the shell through `env:` and is used only as a loop count; `UV_LOCKED` makes uv fail on a stale lockfile instead of re-resolving.

Notifications: none configured (no Slack or email secrets). GitHub emails the committer and watchers on failure by default.

## Validation (step 4)

Done locally:
- Workflow parses as YAML; 5 jobs and 4 triggers as intended.
- `uv sync --locked --extra dev` resolves against the committed lockfile with no changes.

Not done:
- **Not run on GitHub yet.** Nothing here proves the Linux runner passes. Likely first-run risks: tests that assume Windows (paths, `start.ps1` handling in `tests/test_boundaries.py`, any real LibreOffice render in `tests/test_pdf_export.py`), and Chrome install on the runner.
- Not linted with `actionlint` (the tool could not be fetched in this session).

## Next steps

1. Push on a branch first and read the first run before merging; fix any Linux-only failures.
2. In GitHub, make the **CI gate** job a required check on `master` (Settings, Branches), once it is green.
3. After the pipeline is green, update `_bmad-output/project-context.md` ("no CI") and the traceability matrix recommendation.
