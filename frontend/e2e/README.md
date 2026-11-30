# Browser tests (Playwright)

End-to-end tests for the Next.js UI, run in your installed Chrome against a **throwaway copy of the app**.
They never touch your real `data/`, `cv/` or the app on ports 3000/8000, and they need no Ollama: a small stand-in server (`e2e/support/fake-ollama.mjs`, port 11500) answers the model calls, so the real app code runs end to end.

## Run

From `frontend/`:

```powershell
npm run test:e2e          # headless, whole suite (builds the UI, seeds data, starts both servers)
npm run test:e2e:ui       # Playwright's interactive UI
npx playwright test e2e/jobs-list.spec.ts --headed      # one file, visible browser
npx playwright test --debug                              # step through
npm run test:e2e:report   # open the last HTML report
```

Requirements: Chrome installed, `uv` and Node on PATH. Ports 3100 and 8100 must be free (stop any
earlier test run). The first run builds the UI into `frontend/.next-e2e` (about 30 s).

## How isolation works

- `playwright.config.ts` starts the API with `APP_DATA_DIR=<repo>/.e2e-data` and the UI on 3100 with
  `API_ORIGIN` pointing at port 8100 and `NEXT_DIST_DIR=.next-e2e` (the proxy target is fixed at build time).
- `e2e/support/seed.py` wipes `.e2e-data/` and rebuilds it through the app's own domain functions: seven jobs
  in known states, a tiny sponsor register, and generated PDFs for one job. It **refuses to run** unless
  `APP_DATA_DIR` is set and is not the real `data/` folder.
- Because the model is not running, tests cover everything that does not call it: the jobs list, sorting and
  filtering, the job page, sponsor override, application tracking and document downloads. Intake extraction, CV reading and
  document generation are covered by the pytest suite with a fake provider; the browser tests cover only the
  validation that fails before the model is called.

## Seeded jobs (titles are the stable handle; ids depend on insertion order)

| Title | State | Used by |
|---|---|---|
| Senior Data Engineer | confirmed sponsor, 82%, link saved | list expand, summary |
| ML Engineer | not on register, 92%, no salary, no link | sorting, override test |
| Platform Engineer | digest import, approximate match, needs review | review banner |
| Backend Developer | still being scored (no error) | scoring state |
| Data Scientist | documents generated (PDF, Word) | download test |
| Applied Test Role / Discard Test Role | ready for review | apply / discard tests |
| Followup Test Role | applied 5 days ago, day 3 follow-up due | follow-up test (completes it) |
| Shipped Role | applied now, with PDF files | Recently applied and download test |

The seed also creates a roadmap (goal and three milestones). No CV is seeded, so the Profile tests see "No CV yet".

Tests that change data use their own job (or restore it, like the override test), so the order of tests does not matter.

`digest-import.spec.ts` (adds jobs) and `generate-documents.spec.ts` (uploads a CV, which the Profile specs assert is absent) change shared data, so they run in their own Playwright project (`imports`) that depends on the main one and runs last. Totals asserted elsewhere (for example `9 of 9 shown`) are for the seeded data only, and come from `seed-data.json`, so they are never typed twice.

## Structure

```
e2e/
  *.spec.ts                 Given/When/Then tests, one file per area (smoke, jobs-list, job-detail, applications,
                            intake-validation, profile-upload, roadmap-settings, keyboard, digest-import)
  support/fixtures/index.ts `test` with `api` (direct API client) and `openJob(title)`
  support/helpers/api.ts    jobIdByTitle
  support/seed.py           builds the seeded data above
  support/seed-data.json    the seeded jobs and roadmap; seed.py and the specs both read it (via seed-data.ts)
```

## Conventions

- Select by role, label and visible text (`getByRole`, `getByLabel`), not `data-testid`: the UI follows
  `UI_STANDARDS.md`, so accessible names are the contract and the tests double as an accessibility check.
- One behaviour per test; assert the outcome the user sees. Wait with web-first assertions (`expect(...).toBeVisible()`),
  never fixed sleeps.
- New seeded data goes in `seed-data.json` (and `seed.py` if it needs extra rows or files), keyed by a unique title. Specs import it from `support/seed-data`; do not retype titles, scores or totals.
- A test that changes data restores it in `afterEach` (see the roadmap spec), or owns a seeded job that only it changes.
- Traces, screenshots and video are kept only on failure (`test-results/`, git-ignored).

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `port 3100/8100 is already in use` | An earlier run is still alive. Stop it (`Get-NetTCPConnection -LocalPort 3100,8100`), then rerun. |
| `chrome` channel not found | Install Google Chrome, or change `channel` in `playwright.config.ts` and run `npx playwright install chromium`. |
| API starts but pages show 500 | The UI build points at the wrong API. Delete `frontend/.next-e2e` and rerun so it rebuilds with `API_ORIGIN`. |
| `Refusing to seed` | `APP_DATA_DIR` is unset or is the real `data/`. Use the default (`<repo>/.e2e-data`). |
| A test passes alone but fails in the suite | It depends on data another test changed. Give it its own seeded job in `seed.py`. |

## CI notes

No CI exists yet. A job would need Node, `uv`, Chrome, and `npm run test:e2e`; retries are off (`retries: 0`) because the applications specs change seeded jobs and are not retry-safe; with `CI` set, the LibreOffice PDF test fails instead of skipping if `soffice` is missing.
