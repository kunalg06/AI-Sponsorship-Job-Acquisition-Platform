---
stepsCompleted: ['step-01-load-context', 'step-02-discover-tests', 'step-03-quality-evaluation', 'step-03f-aggregate-scores', 'step-04-generate-report']
lastStep: 'step-04-generate-report'
lastSaved: '2026-11-30'
inputDocuments:
  - _bmad/tea/config.yaml
  - _bmad-output/project-context.md
  - _bmad-output/test-artifacts/automation-summary.md
  - frontend/playwright.config.ts
  - frontend/e2e/**
  - tests/**
---

# Test Quality Review: whole suite (Playwright browser tests + pytest)

**Quality score: 84 / 100 (Grade B, "Good")**
**Reviewed:** 2026-11-30 · **Reviewer:** Murat (Test Architect) · **Scope:** suite (all tests in the repo)
**Recommendation:** Approve with comments. There is one HIGH finding (an order-dependent test); fix it, but it blocks nothing today.

> `test-review` scores quality only, not coverage. For requirement coverage and the gate decision, run `bmad-testarch-trace`.

## How this review was run

- Execution mode: sequential. I scored the four dimensions myself from the code, not through subagents.
- Evidence: every spec file in `frontend/e2e` read in full, `playwright.config.ts`, `seed.py`, and AST/grep scans over all 34 pytest files.
- One measurement: `uv run --extra dev python -m pytest tests` → **484 passed in 53.9 s**. This includes the real LibreOffice PDF test, which was not skipped on this machine.
- **Not measured:** the browser suite's wall-clock time and flake rate. I did not run it. The app was stopped, and the build step makes it slow. Performance findings for the browser suite are therefore from structure, not stopwatch.
- Not applicable here: BDD ids and P0-P3 markers (the project does not use them), data factories (a seeded throwaway DB is used instead), network mocking (everything is local).

## Score breakdown

| Dimension | Weight | Score | HIGH | MED | LOW |
| --- | --- | --- | --- | --- | --- |
| Determinism | 30% | **86** | 0 | 2 | 2 |
| Isolation | 30% | **78** | 1 | 2 | 1 |
| Maintainability | 25% | **86** | 0 | 2 | 2 |
| Performance | 15% | **88** | 0 | 2 | 1 |
| **Overall** | | **84 (B)** | **1** | **8** | **6** |

Scoring rule from the skill: 100 minus (10 per HIGH, 5 per MEDIUM, 2 per LOW), per dimension, then weighted.
Two severities are my judgment calls (flagged below as "downgraded") where the literal rubric would have scored harsher.

## Quality criteria assessment

| Criterion | Status | Notes |
| --- | --- | --- |
| Hard waits (`waitForTimeout`, sleeps) | ✅ PASS | None in the browser suite. Two bounded `time.sleep(0.5)` in pytest, see D1. |
| Determinism (no conditionals) | ✅ PASS | No `if`/`try`/random/`Date.now` in any spec. Time-relative data is built from offsets in `seed.py`. |
| Isolation | ⚠️ WARN | Order dependence in `digest-import.spec.ts`; non-idempotent mutations elsewhere. |
| Fixture patterns | ✅ PASS | `api` and `openJob` fixtures with disposal; role/label selectors throughout. |
| Network-first | ✅ PASS (N/A) | Real local API, no mocking, no model calls. |
| Explicit assertions | ✅ PASS | No assertion-free tests among 459 pytest functions; every spec asserts visible outcomes. |
| Test length | ✅ PASS | Longest browser test 12 lines; **no pytest test exceeds 60 lines.** Specs are 24-57 lines. |
| Test duration | ✅ PASS (pytest) / ❓ unmeasured (browser) | Slowest pytest test 3.7 s. |
| Selectors | ✅ PASS | Role/label/text, no CSS chains, no `page.$$`. Eight `.first()` uses, see D2. |
| Flakiness patterns | ⚠️ WARN | Retry interaction with non-idempotent tests, see I2. |

## Key strengths

1. **The browser suite is safe to run.** `seed.py` refuses to run without `APP_DATA_DIR` or against the real `data/`, the DB is wiped and reseeded on every run (`reuseExistingServer: false`), and it uses its own ports and `.next-e2e` build folder.
2. **No model dependency in either suite.** pytest uses `FakeProvider`; the browser tests seed jobs directly. Both are deterministic and run offline.
3. **Accessible, resilient selectors.** Everything goes through roles, labels and names (`getByRole("columnheader", …)`, `getByLabel(…)`). This doubles as a11y checking and survives restyling.
4. **Small, single-purpose tests.** Tests average well under 20 lines. No shared helper is copy-pasted across pytest files, which is unusual at 459 tests.
5. **Time-relative data is built from offsets.** The "applied 5 days ago" seed and the pytest `timedelta` stamps use generous margins (400 days vs a 30-day TTL, 600 s vs a stale threshold).
6. **Environment is restored.** All `monkeypatch.setenv` calls are auto-reverted; every pytest file that touches disk uses `tmp_path`.
7. **Mutation-checked.** Per the automation summary, new tests were verified to fail when the behaviour was broken, so they are not vacuous.

## Findings

### HIGH (1)

**I1. Test B depends on test A in `digest-import.spec.ts`**
`frontend/e2e/digest-import.spec.ts:32` ("importing the same file again creates nothing new") asserts `"0 imported, 3 duplicates skipped"`. That only holds if the test at line 15 already imported the file.
- Fails if run alone (`--grep "same file again"`), if line 15's test is skipped or reordered, or if the first test is retried after a partial import.
- Fix: make the second test self-contained. Import once inside the test (via `api.post` or by uploading twice in the same test), then assert on the second result. Or merge the two into one test with two labelled steps (`test.step`).

### MEDIUM (8)

**I2. Mutating tests are not idempotent and CI retries would break them.**
`applications.spec.ts:4`, `:12`, `:18` change seeded jobs (applied, discarded, follow-up completed) and never restore them. `playwright.config.ts:20` sets `retries: 1` on CI. A retry of the follow-up test finds `toHaveCount(1)` already 0 and fails again; a retry of "I applied" starts from an already-applied job. Today it works only because each run reseeds. Fix: either set `retries: 0` for the chrome project, or reset the affected rows in a `beforeEach`. I have not checked whether the existing API routes can undo "applied" and "discarded"; if not, a reseed per spec file is the fallback.

**I3. Roadmap test restores state only when it passes.**
`roadmap-settings.spec.ts:16-18` restores "pending" as the last lines of the test body. If an earlier assertion fails (line 11 or 14), the milestone stays "done" and later tests or retries see a changed roadmap. Fix: put the restore in `test.afterEach` or a `try/finally`.

**D1. Sleep-based thread synchronisation in two pytest tests.**
`tests/test_ingest.py:192-193` and `tests/test_jobs_db.py:407-408` hold a SQLite write lock with `time.sleep(0.5)` and then commit while another thread waits. On a heavily loaded machine the waiter may not have started waiting within 0.5 s, so the test would pass without exercising the busy path (a false pass, not a false fail). Fix: signal with a `threading.Event` set just before the waiter blocks, and commit once the event fires.

**D2. `.first()` hides duplicate matches (8 uses).**
`job-detail.spec.ts:26,32,35,38`, `jobs-list.spec.ts:20,42,55`, `roadmap-settings.spec.ts:26`. Where the intent is "exactly one", `.first()` lets a duplicated element slip through. Fix: use exact locators or `toHaveCount(1)` where uniqueness matters. Leave the rest.

**M1. Seeded values are string literals in both `seed.py` and the specs (downgraded from HIGH).**
Titles, scores, salaries and totals such as `"82% match"`, `"£75,000"`, `"ML Engineer"` at 92%, `"9 of 9 shown"` (`jobs-list.spec.ts:12,27,36`) appear separately in `seed.py` and in the specs. Adding one seeded job breaks several tests at once. Fix: export the seed's job list as `e2e/support/seed-data.json` and import it into the specs for titles and totals.

**M2. Three oversized pytest files.**
`test_jobs_cli.py` (1,552 lines), `test_jobs_db.py` (894), `test_resume_extract.py` (611). Individual tests are fine; the files are hard to navigate. Fix: split by feature when next touched. No urgency.

**P1. Browser tests are strictly serial (downgraded from HIGH).**
`workers: 1`, `fullyParallel: false`. This is justified by the single shared DB, so I did not treat it as a defect. But about 24 of the 33 tests are read-only (smoke, jobs-list, keyboard, intake-validation, profile-upload, five of the six job-detail tests, and the "Recently applied" test). A second Playwright project for read-only specs, run with several workers, would cut wall-clock time. Only worth doing once the suite takes long enough to matter; I have not measured it.

**P2. Every browser run does a full `npm run build` plus reseed.**
`playwright.config.ts:47` (240 s budget). Correct for isolation (rewrites are baked at build time), but there is no quick path while iterating on a single spec. Fix: document `PW_SKIP_BUILD`-style reuse of an existing `.next-e2e` build, or accept the cost.

### LOW (6)

| # | Where | Issue | Fix |
| --- | --- | --- | --- |
| D3 | `tests/test_pdf_export.py:95` | Skips silently when LibreOffice is absent, so on a machine without it the PDF path goes unverified with a green run. | Fail (not skip) when `CI` is set. |
| D4 | whole browser suite | Two PDF downloads (`applications.spec.ts:30-35`, `job-detail.spec.ts:46-50`) check content-type, but only one checks the `%PDF` magic bytes. | Add the magic-byte check to the applications test. |
| I4 | `jobs-list.spec.ts:12,27,36` | Totals ("9 of 9", "1 of 9") couple the specs to every other spec leaving the job count unchanged; this is why `digest-import` must run last. | Covered by M1. Consider asserting on specific rows rather than totals. |
| M3 | `applications.spec.ts:30-35`, `job-detail.spec.ts:46-50` | Same download-and-check-PDF logic written twice. | Move to a `expectPdfDownload(page, href)` helper in `support/helpers`. |
| M4 | all specs | Only `smoke.spec.ts` uses Given/When/Then comments. Test names are otherwise clear, so this is cosmetic. | Pick one style. Not needed. |
| P3 | pytest | 54 s sequential with no `pytest-xdist`. | Optional. Only if the suite grows. |

## What I deliberately did not flag

- No data-factory library. A seeded throwaway DB is the right tool for a local single-user app.
- `retries: process.env.CI ? 1 : 0`. Sensible default; see I2 for the one interaction that needs attention.
- `video: retain-on-failure` and traces: correct, low cost.
- 484 tests in 54 s is fast. The slowest test is 3.7 s.

## Resolution (same day, branch `test/review-fixes`)

| Finding | Status |
| --- | --- |
| I1 digest re-import depends on test 1 | **Fixed.** The test imports the file itself first; verified passing alone with `--no-deps -g "same file again"`. |
| I2 non-idempotent mutations vs retries | **Fixed by policy.** `retries: 0`, documented in the spec and README. No per-row reset exists in the API, so the tests keep relying on a fresh seed each run. |
| I3 roadmap restore only on pass | **Fixed.** `afterEach` resets milestones through the API. |
| D1 sleep synchronisation | **Fixed, with a correction.** The hold is now timed from a `threading.Event` set by the waiter. My review said a slow waiter could give a false *pass*; it would have given a false *fail* (the `elapsed >= hold` assertion), so the fix removes a load-dependent flake rather than a hidden pass. |
| D2 `.first()` | **Partly fixed.** Removed where it was not needed (jobs-list, applications). Six remain where two elements legitimately match (job-detail badge plus callout, settings), plus the intentional "first table row" check. |
| D3 LibreOffice skip | **Fixed.** Fails instead of skipping when `CI` is set. |
| D4 / M3 PDF check duplication | **Fixed.** One `expectPdfAt` helper (status, type, `%PDF`) used by both specs. |
| M1 / I4 seed literals | **Fixed.** `seed-data.json` is read by `seed.py` and the specs; totals derive from it. |
| M2 oversized pytest files | **Not done.** Splitting 3,000 lines of passing tests is churn with risk and no behaviour gain; do it when next touching those files. |
| P1 parallel read-only specs | **Not done.** The whole browser run measures 52 s (33 tests, including build), so there is nothing to gain yet. |
| P2 build on every run | **Not done.** Same reason; 52 s total. |
| M4, P3 | **Not done.** Cosmetic / premature. |

Re-measured after the fixes: 33 browser tests pass (52 s including build and seed); pytest 484 passed.

## Recommended order of work (original)

1. **I1** (HIGH): make the digest-import re-import test self-contained. Small.
2. **I3, I2**: restore in `afterEach`, decide retry policy. Small, and needed before adding CI.
3. **M1**: share seed data with the specs. Medium, prevents the most churn as the seed grows.
4. **D1**: replace the two `sleep` synchronisations with events. Small.
5. Everything else: when you are next in those files.

## Next steps

- **Re-review needed?** Yes, a quick one after I1-I3 and M1 land. These five changes should move the score to roughly 90 (grade A).
- Run `bmad-testarch-trace` for requirement coverage against SPEC.md (not scored here).
- Run `bmad-testarch-ci` before relying on retries (see I2).

## Decision

**Approve with comments.** No flaky or unsafe test was found. The suite is fast, deterministic and well isolated from the real data. The one HIGH issue only bites when tests are run singly or reordered.

## Appendix: violation summary by location

| Location | Severity | Criterion | Issue |
| --- | --- | --- | --- |
| `e2e/digest-import.spec.ts:32` | HIGH | Isolation | Depends on the test at line 15 |
| `e2e/applications.spec.ts:4,12,18` | MEDIUM | Isolation | Non-idempotent; breaks on retry |
| `e2e/roadmap-settings.spec.ts:16` | MEDIUM | Isolation | Restore not in `finally`/`afterEach` |
| `tests/test_ingest.py:192`, `tests/test_jobs_db.py:407` | MEDIUM | Determinism | `sleep` used as synchronisation |
| `e2e/*.spec.ts` (8 sites) | MEDIUM | Determinism | `.first()` hides duplicates |
| `e2e/*.spec.ts` + `seed.py` | MEDIUM | Maintainability | Seed values duplicated as literals |
| `tests/test_jobs_cli.py` etc. | MEDIUM | Maintainability | Files over 600 lines |
| `playwright.config.ts:18-19` | MEDIUM | Performance | Read-only specs not parallelised |
| `playwright.config.ts:47` | MEDIUM | Performance | Full build on every run |
| 6 further items | LOW | Various | See table above |

## Review metadata

- Date: 2026-11-30 · Knowledge base used: `test-quality`, `test-levels-framework`, `selector-resilience`, `timing-debugging`, `test-healing-patterns`; Playwright Utils fragments not applied (library not installed in the project).
- Quality trend: first review, no previous score.
