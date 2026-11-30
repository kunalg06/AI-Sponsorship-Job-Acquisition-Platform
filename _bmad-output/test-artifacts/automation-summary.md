---
stepsCompleted: ['step-01-preflight-and-context', 'step-02-identify-targets', 'step-03-generate-tests', 'step-04-validate-and-summarize']
lastStep: 'step-04-validate-and-summarize'
lastSaved: '2026-11-30'
inputDocuments:
  - _bmad-output/test-artifacts/framework-setup-progress.md
  - _bmad-output/project-context.md
  - SPEC.md
  - docs/ARCHITECTURE.md
  - frontend/playwright.config.ts
  - frontend/e2e/README.md
  - pyproject.toml
  - frontend/package.json
  - .claude/skills/bmad-testarch-automate/resources/knowledge/{test-levels-framework,test-priorities-matrix,data-factories,selective-testing,ci-burn-in,test-quality}.md
---

# Automation summary

## Step 1: Preflight and context

- **Stack:** `fullstack` (Python FastAPI backend + Next.js 16 frontend).
- **Frameworks verified:** Playwright 1.65.1 in `frontend/` (`playwright.config.ts`, `e2e/`, 16 tests passing, installed Chrome); pytest configured in `pyproject.toml` (473 tests passing). No root `conftest.py`, by design: each test builds its own fixtures, so pytest config in `pyproject.toml` counts as the backend test config.
- **Mode: Standalone.** No story, tech spec or test-design document exists; `SPEC.md` and `docs/ARCHITECTURE.md` serve as requirements context.
- **TEA flags:** `tea_use_playwright_utils: true` (package not installed; not required by the existing suite), `tea_use_pactjs_utils: false`, `tea_pact_mcp: none`, `tea_browser_automation: auto`, `test_stack_type: auto`, `risk_threshold: p1`.
- **Playwright loading profile:** Full UI+API (browser tests exist). Pact: not relevant (single-process modular monolith).
- **Existing coverage to build on:**
  - pytest: one file per module; real SQLite in `tmp_path`; `FakeProvider` for the LLM; `TestClient(create_app(settings))` for the API.
  - Playwright: `smoke`, `jobs-list`, `job-detail`, `applications` specs against a seeded throwaway folder (`APP_DATA_DIR`), no Ollama.
- **Knowledge fragments loaded (core tier):** test-levels-framework, test-priorities-matrix, data-factories, selective-testing, ci-burn-in, test-quality. Priority levels P0 to P3 and the level matrix (unit / integration / E2E) apply.

## Step 2: Targets and coverage plan

**Method:** Standalone code analysis. Browser exploration (`playwright-cli`) is not installed, so the fallback applies: route
handlers in `src/api/app.py` (25 routes), UI pages in `frontend/src/app` (6), and a route-by-route and flow-by-flow scan of
existing pytest and Playwright tests. Pact/contract testing is not relevant (one process, one repo).

**Scope: selective, critical-path gaps** (`risk_threshold: p1`). The Python domain and service layers are already covered
(473 tests); this run targets what is missing at the API contract and browser levels.

### Findings

| Area | Existing coverage | Gap |
|---|---|---|
| API routes | All routes touched by pytest except one | `GET /api/applications/recent` has only a service-level test, no HTTP contract test; `limit` bounds on `GET /api/jobs` and 404s are not asserted over HTTP |
| Digest import (no model needed) | pytest | No browser test: CSV upload, import report, duplicates, malformed rows |
| Profile page | pytest (service) | No browser test of upload validation (too short, wrong type) and "current CV unchanged" |
| Roadmap page | pytest (db, planner) | No browser test of changing a milestone status |
| Applications page | one apply test | Follow-ups due (day 3/7/14) and "mark done" untested in the browser |
| Dashboard "Recently applied" | service-level | No browser test of an applied job with its files |
| Settings page | API test for `/api/config` | Page itself untested |
| Jobs intake form | pytest | Validation message and preserved input (SPEC NFR-05) untested in the browser; the model-backed path stays in pytest |
| Keyboard use | none | Sort and expand are real buttons; no test proves keyboard operation (SPEC NFR-05) |

### Plan

| Pri | Level | Test | Notes |
|---|---|---|---|
| P1 | API (pytest) | `GET /api/applications/recent`: applied job with files; missing file flagged `exists: false`; non-applied job excluded | Real SQLite, `TestClient` |
| P1 | API (pytest) | `GET /api/jobs?limit=0` and `limit=501` return 422; unknown job id returns 404 on job, documents and outreach routes | HTTP contract |
| P1 | API (pytest) | Intake validation over HTTP: 39-char text, bad URL scheme, over-length text return 422 with `category: invalid_input`, `retryable: false` | No model reached |
| P1 | E2E | Digest import: valid rows appear with source "Digest import"; re-import reports duplicates skipped; malformed row reported | CSV built in the test; no model |
| P1 | E2E | Follow-ups: applied job older than 3 days shows "Day 3 follow-up"; "Mark follow-up done" removes it | Needs one seeded applied job |
| P1 | E2E | Profile: too-short `.txt` and unsupported file type show an error and leave the current CV | Fails before the model is called |
| P1 | E2E | Intake: too-short text shows the error and keeps the text in the box | Fails before the model is called |
| P2 | E2E | Recently applied: applied job lists its PDF and Word files with working download links | Seeded applied job with files |
| P2 | E2E | Roadmap: set a milestone to done, reload, it stays done | Needs seeded roadmap |
| P2 | E2E | Settings: configuration lists the four databases; model card present | Does not depend on Ollama state |
| P2 | E2E | Keyboard: Tab to a sort header and press Enter sorts; Enter on a row toggle expands | Accessibility contract |
| P3 | E2E | Burn-in: run the changed specs repeatedly to look for flakiness, including the earlier unexplained Applications failure | See step 4 |

**Justification:** these are the user-visible flows that depend on no LLM, so they can be asserted deterministically and
cheaply. Model-dependent flows (intake extraction, CV read, document generation, outreach) stay in pytest with a fake provider.
**Test-data impact:** the digest import adds jobs, so existing list assertions must not hard-code a total of 7.

## Step 3: Test generation

**Execution mode: sequential** (no subagents were requested). Tests were written directly into the repo rather than
through the template's `/tmp` JSON hand-off files (and `/tmp` is the stray `E:	mp` under Git Bash).

### API (pytest, `tests/test_api.py`: +11 tests, now 23)
- `GET /api/applications/recent`: lists only applied jobs; a deleted file is reported as `exists: false`; empty list when nothing applied.
- `GET /api/jobs?limit=`: 0, -1, 501 are 422; 1 and 500 are 200.
- Unknown job and unknown document download are 404.
- Intake: non-http URL and an over-long posting are refused over HTTP (`invalid_input`, not retryable) before the model is called.
- (Earlier, same PR set: `APP_DATA_DIR` isolation, 2 tests.)

### Browser (Playwright, `frontend/e2e`: +17 tests, now 33)
| File | Tests | Priority |
|---|---|---|
| `digest-import.spec.ts` | valid rows + blank row + duplicate reported; sheet score kept separate; re-import creates nothing; missing Company column rejected | P1 |
| `applications.spec.ts` (+2) | follow-up due after 5 days listed and completed; Recently applied files download as PDF | P1/P2 |
| `intake-validation.spec.ts` | button disabled when empty; too-short text and bad URL give a clear error and keep the text | P1 |
| `profile-upload.spec.ts` | too little text, PDF, non-UTF-8 refused; no CV stored | P1 |
| `roadmap-settings.spec.ts` | milestone status survives reload; settings lists four databases, read-only | P2 |
| `keyboard.spec.ts` | skip link, Enter sorts, Enter/Space expands with `aria-expanded`, `aria-current` | P2 |

Seed extended (`seed.py`): two applied jobs (one due for follow-up, one with files) and a roadmap. A second Playwright
project (`imports`) runs the digest import last because it adds jobs.

## Step 4: Validation and summary

- **Browser suite:** 33/33 on the first run and on three further consecutive runs (burn-in, reseeded each time). The Applications
  test that failed once during framework setup has passed in every full run since (more than 8); its cause is still unidentified.
- **pytest:** 484 passed (473 before this run).
- **Tests can fail:** two deliberate breakages were caught, then reverted: loosening the `limit` lower bound failed the limit test;
  removing `aria-sort` failed the sort tests in two specs.
- **Quality bar** (`test-quality.md`): no hard waits, web-first assertions, one behaviour per test, each test under 60 s (suite ~50 s),
  no shared mutable state between tests (own seeded job or restored).
- **Not covered, by design:** anything that needs the model in the browser (intake extraction, CV read, document generation,
  outreach, duplicate review): these stay in pytest with a fake provider. No CI exists. Mobile width and measured contrast are not tested.
- **Open gaps:** a browser test of the duplicate-review dialog and of the Re-run checks button would need a fake model endpoint;
  `GET /api/applications/recent` limit behaviour is not tested; no visual-regression tests.
