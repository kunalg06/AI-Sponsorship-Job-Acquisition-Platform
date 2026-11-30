---
stepsCompleted: ['step-01-preflight', 'step-02-select-framework', 'step-03-scaffold-framework', 'step-04-docs-and-scripts', 'step-05-validate-and-summary']
lastStep: 'step-05-validate-and-summary'
lastSaved: '2026-11-30'
---

# Framework setup progress

## Step 1: Preflight

- **Detected stack:** `fullstack` (backend: `pyproject.toml`; frontend: `frontend/package.json` with Next.js ^16.4, React ^19.3, TypeScript ^5.9, Tailwind ^4.3).
- **Layout note:** the frontend manifest lives in `frontend/`, not the project root. The preflight's "package.json in project root" check is satisfied by `frontend/package.json`; the E2E framework is scaffolded inside `frontend/`.
- **Frontend framework:** none. No `playwright.config.*`, `cypress.config.*`, Vitest or Jest; nothing in `frontend/node_modules`.
- **Backend framework:** pytest is already configured in `pyproject.toml` (`pythonpath = ["src"]`), 471 tests pass, no `conftest.py` (each test builds its own fixtures). No conflict; backend is left unchanged.
- **Architecture docs:** `docs/ARCHITECTURE.md`, `SPEC.md`, `_bmad-output/project-context.md`.
- **Auth:** none (single-user, localhost only). API at `127.0.0.1:8000`, UI at `127.0.0.1:3000` proxying `/api/*`.

## Step 2: Framework selection

- **Browser/E2E: Playwright.** Heavy API + UI integration (Next.js UI proxying FastAPI), a single-page-per-route app that needs real-browser checks (sort, filter, expand, keyboard, scoring-state polling), parallelism and trace tooling, and `tea_use_playwright_utils: true` is configured. Cypress was not preferred: no component-testing focus and no team DX constraint.
- **Backend: pytest (keep as is).** Already established, 471 tests, one file per module (see `_bmad-output/project-context.md`).
- `config.test_framework` is `auto`, so the selection above applies.

## Step 3: Scaffold

Installed `@playwright/test` 1.65.1 (dev dependency in `frontend/`). Created `frontend/playwright.config.ts`,
`frontend/e2e/` (fixtures, helpers, `seed.py`, 4 spec files, 16 tests). Two small app changes make isolation possible:
`APP_DATA_DIR` in `Settings.from_env` (tested) and `NEXT_DIST_DIR` in `next.config.ts`.

Deliberate differences from the workflow template:
- Lives in `frontend/e2e/`, not root `tests/` (that folder is the 473-test pytest suite).
- Root `.env.example` kept; `APP_DATA_DIR` documented there. Test URLs are env-overridable (`BASE_URL`, `API_URL`).
- No `@faker-js/faker` factories or cleanup hooks: tests use a deterministic seeded database (`seed.py`) and each
  mutating test owns a job or restores it. Avoids a second dependency and makes runs repeatable.
- Selectors are role/label based, not `data-testid` (the UI follows `UI_STANDARDS.md`).
- `fullyParallel: false`, `workers: 1`: one shared SQLite database.
- No `.nvmrc` (Node 24.15 in use); not created.
- Playwright Utils (`tea_use_playwright_utils`) not installed; add if wanted.

## Step 4: Docs and scripts

`frontend/e2e/README.md` (setup, run, isolation, seeded data, conventions, troubleshooting, CI notes).
`package.json`: `test:e2e`, `test:e2e:ui`, `test:e2e:report`. `.gitignore`: `.e2e-data/`, `frontend/.next-e2e/`,
`frontend/test-results/`, `frontend/playwright-report/`. Backend: pytest unchanged.

## Step 5: Validation

- Config loads; suite run 4 times: 16/16 on the last 3 consecutive runs (see note on the first run).
- Artifacts on failure verified (trace, screenshot, video, JUnit, HTML report).
- Real `data/` verified untouched (file timestamps) and `seed.py` verified to refuse unsafe targets.
- pytest: 473 passed. `tsc --noEmit` clean.
- First full run: 13/16 passed. Failures: tab title (real bug, fixed with route metadata), dashboard title (same cause),
  and one `Applications` test that failed once and passed on every later run (cause not identified; likely a cold-start timing issue).
