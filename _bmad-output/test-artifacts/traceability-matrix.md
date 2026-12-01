---
stepsCompleted: ['step-01-load-context', 'step-02-discover-tests', 'step-03-map-criteria', 'step-04-analyze-gaps', 'step-05-gate-decision']
lastStep: 'step-05-gate-decision'
lastSaved: '2026-12-01'
re-evaluated: 'after the P0 fixes, the FR-04/FR-05 spec revisions, the FR-01/FR-07 tests, NFR-02 stage start times (2026-11-30), then undo, the stacked Jobs list with its accessibility work, and mcp 2.x (2026-12-01)'
coverageBasis: 'acceptance_criteria'
oracleConfidence: 'high'
oracleResolutionMode: 'formal_requirements'
oracleSources: ['SPEC.md §5 (FR-01..FR-11)', 'SPEC.md §6 (NFR-01..NFR-05)', 'SPEC.md §13 (approval boundaries)', 'SPEC.md §14 (acceptance criteria)', 'SPEC.md §12 (fixture list)']
externalPointerStatus: 'not_used'
gateDecision: 'PASS'
---

# Traceability Matrix & Gate Decision: AI Sponsorship Job Acquisition Platform

**Date:** 2026-12-01 (refresh; first run 2026-11-30) · **Reviewer:** Murat (Test Architect) · **Oracle:** `SPEC.md` (formal requirements, high confidence)

## Gate decision: PASS (re-evaluated four times; first run was FAIL)

> **Update, same day.** First run: P0 25%, P1 56%, overall 41%. Then: SPEC FR-04 and FR-05 were revised to match what shipped (your decision), and 3 test files were added or extended (`tests/test_boundaries.py`, 8 tests; one FR-04 timestamp test). All four of those items are now FULL, so **P0 is 100%**. **Second update:** FR-01 (register download and import record, 5 tests, plus a small `register_imports` table) and FR-07 (a browser test of upload CV, generate, download and reuse, through a stand-in model server) are now FULL too. NFR-02 stays PARTIAL because I found a real gap: stages record when they *finish* and fail, not when they *start*. P1 is now 89%, overall 76%. The tables below show the current state.

> **Fourth update (2026-12-01).** Four product changes landed since: undo for Applied/Discarded (with a guard that rejects undo on an undecided job), the Jobs list that stacks by container width with named links, hidden column labels and a caption per layout, the job-page verdict sentence, and `mcp` 2.x. The SPEC does not mention any of them, so they are traced under "Beyond the SPEC" below and **do not enter the gate math**. Against the SPEC itself nothing moved: P0 100%, P1 100%, overall 82% (14 of 17 FULL). NFR-05 stays PARTIAL, but one of its gaps (mobile width) is now asserted. One new gap, the verdict sentence having **no direct test** (N-02), was closed the same day by `frontend/e2e/verdict-sentence.spec.ts` (8 tests).

> **Third update:** NFR-02 is FULL. Each stage now records when it *started* (new columns `sponsor_started_at`, `salary_started_at`, `match_started_at`, shown as `stage_times` in the job detail), as well as when it finished (`*_checked_at`) and when it failed (`stage_error.at`). Four tests assert the order, the failed-retry case, stages that did not run, and that an older database gains the columns. P1 is now 100% and overall 82%, so the gate is **PASS**.

| Criterion | Required | Actual | Status |
| --- | --- | --- | --- |
| P0 coverage | 100% | **100%** (4 of 4 FULL) | ✅ MET |
| P1 coverage | ≥90% target, ≥80% minimum | **100%** (9 of 9 FULL) | ✅ MET |
| Overall coverage | ≥80% | **82%** (14 of 17 FULL) | ✅ MET |

**Read this before the verdict:** the rule counts only FULL coverage, and I applied it strictly. **No requirement is untested** (0 NONE; all 17 have tests). Three P2 items are still not FULL (FR-08 integration-only; FR-10 and NFR-05 partial); they do not block the gate, and are listed under "Remaining gaps". No waiver was used. The oracle is a formal spec (high confidence), so the PASS is unconditional.

## Method

- Oracle: SPEC FR-01..FR-11, NFR-01..NFR-05, plus §13 (human-approval boundaries) as one item (`SEC-13`). §14 acceptance criteria are traced separately below. §12's fixture list was used as a checklist.
- Mapped against 35 files under `tests/` (488 test functions, 513 cases) and 11 Playwright specs (48 tests). Test files were read by name and by targeted greps; I verified each suspected gap in the code before recording it (evidence column).
- Statuses: **FULL** = every bullet of the requirement is asserted; **PARTIAL** = some bullets asserted, some not; **INTEGRATION-ONLY** = tested through the API/service but never through the UI the user uses; **NONE** = nothing. Gate math counts FULL only.
- Priorities (project-specific, P0 = could harm the user or break a hard rule in SPEC): P0 = never-invent / never-guess sponsor, privacy, human-approval boundaries; P1 = core workflow; P2 = supporting.
- Run for this refresh: pytest **513 passed** (re-run during this report). Browser **48 passed** (the full suite, run after adding the verdict-sentence spec). Not run: a real screen reader, the real model, `start.ps1` as a test.

## Traceability matrix

| ID | Requirement | Pri | Coverage | Tests (level) | Gaps (verified) |
| --- | --- | --- | --- | --- | --- |
| FR-01 | Sponsor register ingestion | P1 | **FULL** | `test_ingest.py` (20: parse, normalise, T/A aliases, reingest replaces, lookup, batch limits, source date), `test_normalize.py` (8) (unit/integration) | ~~The official GOV.UK **download** path (`register/ingest.py:22`, `urlopen`) is never exercised, only local CSVs. Refresh is CLI-only (`register/cli.py`); no API route or UI. Source *URL* and import timestamp are not asserted (only `source_updated`).~~ **Closed:** 5 new tests in `test_ingest.py` patch `urlopen` (URL fetched once with a timeout; BOM-prefixed file handled), assert a new `register_imports` record (source, source date, UTC import time, SHA-256 of the file), that the fingerprint changes only when the file does, that a failed download or a non-register page changes nothing, and that an older database gains the table without losing rows. The product change: `register/db.py` and `ingest.py` now write that record (SPEC FR-01 required it). Refresh remains CLI-only; the SPEC says "on user request", which the CLI satisfies. |
| FR-02 | Job intake (paste + digest; never invent; no URL fetch) | **P0** | **FULL** | `test_job_workflow.py` (`intake_creates_job_and_never_fetches_the_url`, empty/tiny/bad-URL rejected, model-down stores nothing), `test_jobs_extract.py` (sanitize: placeholders, agency-as-employer), `test_acceptance.py` (empty input, malformed import), `test_api.py` (non-http URL, over-long posting) (unit/API); `intake-validation.spec.ts` (3), `digest-import.spec.ts` (3) (E2E) | None. |
| FR-03 | Normalisation and deduplication | P1 | **FULL** | `test_job_workflow.py` (fingerprint, canonical URL, duplicate reviewed not inserted, same company/different role, unnamed employers), `test_acceptance.py::duplicate_paste_never_creates_a_second_row`, `test_jobs_db.py` (source_job_id unique index) (unit/API); `digest-import.spec.ts` re-import (E2E) | None. |
| FR-04 | Sponsor status and override | **P0** | **FULL** | `test_sponsor_check.py` (9: confirmed, not found, cannot verify, fuzzy incl. multiple candidates, route preference, active and lapsed override), `test_api.py` (sponsor check incl. redacted), `test_profile_override_recent.py` (override recorded separately, survives rerun, clearable, validation), `test_register_overrides.py` (5) (unit/API); `job-detail.spec.ts` (override set and cleared; approximate match flagged) (E2E) | ~~(a) The override's **audit timestamp** (`sponsor_override_at`, returned as `"at"`, `services/jobs.py:298,369`) is never asserted anywhere.~~ **Closed:** `test_override_records_a_utc_timestamp_and_clearing_removes_it` asserts a UTC timestamp, that it persists, and that clearing removes it. ~~(b) `USER_FLAGGED` exists only in the legacy digest path (`jobs/digest_sponsor.py`); the new app's override offers `confirmed`/`not_applicable`/`clear`, so the SPEC's six-verdict list is not fully reachable.~~ **Closed:** SPEC FR-04 now lists the five register verdicts and the app's three override kinds; `USER_FLAGGED` is documented as legacy-only. |
| FR-05 | Salary and SOC eligibility | P1 | **FULL** (against the revised SPEC) | `test_salary_check.py` (12), `test_mcp_tools.py` (salary threshold), `test_api.py::salary_check_validates_and_returns_verdict`, `test_profile_override_recent.py::salary_is_only_what_the_posting_states` (unit/API); `job-detail.spec.ts` (salary shown / "not stated") (E2E) | ~~**The shipped behaviour differs from the SPEC.** The job workflow copies the salary verbatim and no longer applies the SOC threshold; the UI shows no rule, going rate, source/version date, or calculation (grep of `frontend/src`: none). The threshold code is tested but is not what the app shows. This is a spec-versus-product decision, not a test omission.~~ **Closed by decision:** SPEC FR-05 and acceptance criterion 6 now describe verbatim salary plus a separate calculator, and the existing tests (`test_profile_override_recent.py::salary_is_only_what_the_posting_states`, `test_salary_check.py`, the API test and the E2E salary checks) assert exactly that. The SOC-display gap is now a deliberate non-feature, not an open gap. |
| FR-06 | Profile match scoring | P1 | **FULL** | `test_match_score.py` (8), `test_job_workflow.py` (`no_profile_leaves_match_unscored_not_zero`, failure recorded with stage/retryability, clamp 0-100, imported scores separate), `test_llm_provider.py` (prompt version passed) (unit/API); `job-detail.spec.ts` (match %, scoring state), `jobs-list.spec.ts` (sort by match) (E2E) | Scoring *quality* depends on the real model, which no automated test judges (by design). |
| FR-07 | Resume and cover-letter tailoring | P1 | **FULL** | `test_documents_workflow.py` (19: drafts and history, cache hit/bust/force, missing template, PDF fallback, no-resume error, model down, path-escape refused, portfolio gaps and "Nothing has been sent"), `test_docx_tailor.py` (27), `test_tailor.py` (18), `test_pdf_export.py` (7, incl. a real LibreOffice render), `test_profile_override_recent.py` (rewrite length rules) (unit/API); `job-detail.spec.ts` and `applications.spec.ts` (generated PDFs download) (E2E) | ~~The **Generate documents** button flow is not exercised in a browser (needs the model; known gap). "Ground claims, flag unsupported" is tested only as plumbing (`portfolio_gaps` returned), not against a real model.~~ **Closed** by `generate-documents.spec.ts`: it uploads a CV, generates for a job, checks the result and the "Nothing has been sent" notice, that the CV keeps its own wording when the model proposes no change, that every listed file downloads, and that generating again reuses the saved version. The model is a stand-in HTTP server (`support/fake-ollama.mjs`), so the app code is real. **Still not tested:** the quality of real-model output (by design). |
| FR-08 | Outreach drafts | P2 | **INTEGRATION-ONLY** | `test_outreach.py` (5, LinkedIn limit), `test_outreach_db.py` (11), `test_documents_workflow.py` (limit rejected not truncated, saved for review, retry with overage) (unit/API) | No browser test. Never-send holds by absence (see SEC-13), not by assertion. |
| FR-09 | Application tracker and reminders | P1 | **FULL** | `test_tracker.py` (6), `test_documents_workflow.py` (applied/discarded, day 3/7/14, no duplicate reminders, validation), `test_jobs_digest.py` (due reminders), `test_api.py` (applications flow) (unit/API); `applications.spec.ts` (applied, discarded, follow-up due and completed, recently applied, undo of a discard) (E2E); undo itself: see N-01 | None. |
| FR-10 | Goal and preparation roadmap | P2 | **PARTIAL** | `test_roadmap_db.py` (6), `test_roadmap_planner.py` (8: evaluate new goal), `test_api.py` (roadmap), `test_documents_workflow.py` (milestone status) (unit/API); `roadmap-settings.spec.ts` (view, change status, survives reload) (E2E) | "Evaluate proposed new goals" is unit-tested but **reachable only from the CLI** (`roadmap/cli.py:121`); no API route or UI. Editing the roadmap (not just marking progress) is not tested. |
| FR-11 | Job digest import | P1 | **FULL** | `test_job_workflow.py` (preserves source values, separate scores, reports duplicates/blank rows/missing columns, wrong type and empty file, fractional XLSX values), `test_acceptance.py` (malformed imports, partial import), `test_digest_sponsor.py` (9) (unit/API); `digest-import.spec.ts` (3) (E2E) | None. |
| NFR-01 | Local operation | P1 | **FULL** | `test_acceptance.py` (missing Ollama reported clearly, nothing stored), `test_llm_provider.py` (unavailable, model not found, status endpoint), `test_api.py` (CORS local only), `test_acceptance.py::api_only_accepts_local_origins` (API); `roadmap-settings.spec.ts` (local model card) (E2E) | `start.ps1` itself (AC1) is verified by hand only. |
| NFR-02 | Reliability | P1 | **FULL** | `test_job_workflow.py` (all stages run and record evidence, failure recorded with stage and retryability), `test_acceptance.py` (locked DB gives retryable 503), `test_ingest.py` / `test_jobs_db.py` (busy timeout, concurrent writer), `test_profile_override_recent.py` (rerun does not overwrite decisions), `test_backup_restore.py` (5), `test_atomic_fs.py` (3) (unit/API) | ~~`POST /api/jobs/{id}/rerun` (`api/app.py:196`) has **no HTTP test**.~~ **Closed:** 4 new tests in `test_api.py` (404 for an unknown job; recompute after the register changes with no duplicate job; the user's override survives; a retryable match failure is recorded as data, other stages survive, and a later rerun recovers). **Closed:** stage start times were added (see the Third update above) and are asserted by `test_every_stage_records_a_start_and_a_finish_time_in_order`, `test_a_failed_retry_records_a_start_and_an_error_time_and_does_not_fake_a_finish`, `test_a_stage_that_did_not_run_has_no_times` and `test_a_jobs_database_from_before_stage_start_times_gains_the_columns` (`test_job_workflow.py`), plus the HTTP check in `test_api.py`. |
| NFR-03 | Privacy and security | **P0** | **FULL** | `test_api.py` (secret reported as boolean only, CORS), `test_profile_override_recent.py` (upload validation, filename cannot escape the folder), `test_documents_workflow.py` (download refuses paths outside output dir), `test_backup_restore.py` (5); `profile-upload.spec.ts` (3: too little text, PDF refused, non-UTF-8) (E2E) | ~~(a) "Do not log full resumes": **no test.** `grep` finds no `logging` in `src/`, so it holds today by absence, with nothing to stop a regression. (b) "Bind to localhost": only `start.ps1` and the uvicorn host argument; no test asserts it. (c) `.env` never committed: `.gitignore` only, no test.~~ **Closed** in `tests/test_boundaries.py`: no `logging`/`print` in `src/services` or `src/api`; the API host is `127.0.0.1` and `start.ps1` has no `0.0.0.0`; `.env` is git-ignored; `.env.example` has no secret values. |
| NFR-04 | Performance | P2 | **FULL** | `test_documents_workflow.py` (cache by hash), `test_ingest.py` (indexed lookup, batch limits), `test_job_workflow.py`; `job-detail.spec.ts` (scoring runs in the background with a visible state) (E2E) | None. |
| NFR-05 | Accessibility and usability | P2 | **PARTIAL** | `keyboard.spec.ts` (4: skip link, Enter sorts, details open from keyboard, `aria-current`), `smoke.spec.ts` (titles), `intake-validation.spec.ts` (input kept after errors), `jobs-list.spec.ts` (sort `aria-sort`, filter, empty state) (E2E) | Not asserted: visible focus styles, status not by colour alone, reduced motion (CSS exists at `globals.css:54`), long names/URLs without clipping, measured contrast. ~~Mobile width~~ **Closed:** `jobs-list.spec.ts` now asserts a 600px window has no sideways overflow and that Sort by replaces the headers; with the stacked layout, unique `Open <title>` link names, one caption per layout and hidden column labels are asserted too (N-03). A real screen-reader pass has not been done. |
| SEC-13 | Human-approval boundaries (SPEC §13, AC14) | **P0** | **FULL** | `test_documents_workflow.py:100` ("Nothing has been sent" notice), LinkedIn limit rejected (unit); `applications.spec.ts` (applied only by the user's click) (E2E) | ~~Nothing **asserts** that no send/submit path exists. `grep` of `src/` finds no `smtplib`/`sendmail`/outbound `post`, so it holds by absence only.~~ **Closed** in `tests/test_boundaries.py`: no mail/chat library is imported; only an allow-listed set of modules may import a network library (a new one fails the test until reviewed); only the Ollama client makes HTTP writes; and marking applied/discarded or setting an override makes no non-loopback connection and never touches the model port. **Also:** `test_undo_is_not_an_mcp_action` asserts the web-only undo cannot be reached through `track_application`. |

### Acceptance criteria (SPEC §14)

| # | Criterion | Status | Evidence |
| --- | --- | --- | --- |
| 1 | Starts locally on Windows, documented | Manual | `start.ps1` and `docs/LOCAL_APP.md`; the browser suite starts the stack the same way, but `start.ps1` is not under test. |
| 2 | Next.js ↔ FastAPI over localhost | ✅ | Every browser test goes through the `/api` rewrite. |
| 3 | Uses the existing domain logic | ✅ | Service tests call `src/jobs`, `src/register`, `src/resume`. |
| 4 | Four DBs separate, data preserved | ✅ | `test_api.py` (health), `test_acceptance.py::data_survives_an_application_restart`, `test_backup_restore.py`. |
| 5 | Register import and matching incl. fuzzy/unverified | ✅ | FR-01 and FR-04 rows. |
| 6 | Salary shown as posted; calculator exposes sources | ✅ | Criterion 6 was revised with FR-05 (see above). |
| 7 | Intake from paste and digest | ✅ | FR-02, FR-11. |
| 8 | Duplicates detected and surfaced | ✅ | FR-03. |
| 9 | Scores and explanations; imported scores separate | ✅ | FR-06, FR-11. |
| 10 | CV, cover letter, outreach via local Ollama/Qwen | ⚠️ | Tested with `FakeProvider`; real-model runs were manual (earlier phases). |
| 11 | Documents stored locally, reviewable | ✅ | FR-07. |
| 12 | Tracking and day 3/7/14 reminders, nothing sent | ✅ | FR-09. |
| 13 | Existing MCP tools work | ✅ | `test_mcp_server.py`, `test_mcp_tools.py` (21 with the 2.x rename): tool list and calls, in process. Now on `mcp` 2.3.0 (`MCPServer`); a real stdio session was checked by hand on 2026-12-01 and is **not automated**. |
| 14 | No auto-submit, no sending, no prohibited scraping | ✅ | SEC-13: asserted by `tests/test_boundaries.py`. |
| 15 | Tests pass; documented failure cases handled | ✅ | 513 pytest + 48 browser; §12 fixtures covered (below). |
| 16 | Vercel deferred | ✅ | Phase 7 not started. |

### SPEC §12 fixture checklist

Covered: confirmed direct employer, fuzzy match, agency with redacted client, duplicate URL and company/role, malformed spreadsheet row, LLM malformed JSON / timeout / unavailable Ollama, empty input. **Not clearly covered:** "licensed sponsor but role-specific uncertainty" (the SPEC notes it as a message, not a verdict; no test asserts the explanatory text), "salary below threshold" and "ambiguous SOC mapping" (tested on the legacy threshold code, not on the shipped flow, see FR-05), "unusually long job descriptions" (the over-long *rejection* is tested; a long-but-valid posting is not).

## Beyond the SPEC (informational; not in the gate math)

These behaviours shipped after the SPEC was written and have no requirement ID. They are traced so they do not go dark.

| ID | Behaviour | Pri | Coverage | Tests (level) | Gaps |
| --- | --- | --- | --- | --- | --- |
| N-01 | **Undo** of Applied/Discarded: clears status, date and reminders; stage derived; audited; web-only; undecided job rejected (409) | P1 | **FULL** | `test_documents_workflow.py` (7: takes back applied and removes reminders, takes back a discard, restores the documents stage, audited and unknown job rejected, undecided job rejected and stage untouched, not an MCP action, API accepts `undo`) (unit/API); `applications.spec.ts` (undo a discard, status and message) (E2E) | Not tested: a failed stage write after the clear (two connections; a retry repairs it); undo of a job still being scored. |
| N-02 | **Verdict sentence** on the job page (what is known and unknown; never rates a job or claims eligibility) | P1 | **FULL** | `verdict-sentence.spec.ts` (8: register match says a licence exists and not a promise, not-on-register and no salary stated as facts, approximate match below the line, a score exactly on the line, still being scored, your own override attributed to you (2), and a rule test over every seeded job: three clauses, no rating, prediction or eligibility wording) (E2E) | Checked by mutation: making the not-on-register wording rate the job fails two of the eight. Not covered: a job with no score that is not being scored ("there is no match score"). |
| N-03 | **Stacked Jobs list** by container width, Sort by select, explicit roles, `Open <title>` links, per-layout caption, hidden column labels | P2 | **FULL** (against DOM and layout) | `jobs-list.spec.ts` (narrow window, link names and caption, column labels) (E2E); `keyboard.spec.ts` (4) | A real screen reader (Narrator) has not been run; announcements are asserted only through the DOM. |
| N-04 | **`mcp` 2.x** (`MCPServer`, four tools unchanged) | P1 | **FULL** in process | `test_mcp_server.py` (2), `test_mcp_tools.py` (19) | No automated stdio session. The 2026-12-01 check was by hand. |

## Coverage heuristics

| Signal | Result |
| --- | --- |
| Endpoints with no direct test | None found among the POST routes (`rerun` is now tested; I checked the POST routes, not every GET). |
| Auth/authz | Not applicable: single-user local app. The equivalent (local-origin only) is tested. |
| Error paths | Strong: model down, timeouts, bad JSON, locked DB, bad uploads, bad URLs, malformed imports, unknown ids (404). |
| UI states | Loading/scoring, empty ("No CV yet", "No jobs match"), validation and error are covered; **success toasts and long-content states are not.** |
| Duplicate coverage across levels | Deliberate and justified: rules at unit level, the user path once at E2E. |
| Happy-path-only items | None flagged. |

## Remaining gaps (none blocks the gate)

- Critical (P0, not FULL): **0**. High (P1, not FULL): **0**. Untested outright (NONE): **0**.
- **FR-08 Outreach drafts (P2, INTEGRATION-ONLY):** tested through the API and units; no browser test. The stand-in model server now makes one small.
- **FR-10 Roadmap (P2, PARTIAL):** "evaluate a proposed new goal" is unit-tested but reachable only from the CLI (`roadmap/cli.py`); editing the roadmap itself is not tested.
- **NFR-05 Accessibility (P2, PARTIAL):** visible focus, status-not-by-colour, reduced motion (the CSS exists), long names/URLs, mobile width and measured contrast are not asserted.
- Real-model output quality (grounding, "do not invent") is not tested, by design.
- **N-04:** the MCP server is tested in process only; a stdio smoke test would catch an SDK change at the transport level.
- **Manual and pending:** a Narrator pass over the stacked Jobs list.

## Recommendations

1. ~~Run `bmad-testarch-ci` so the 513 pytest and 48 browser tests, and the boundary tests, run on every push.~~ **Done 2026-12-01** (PR #26, merged as `b9cdc66`): `.github/workflows/test.yml` runs pytest, `tsc` and the Playwright suite on every push and pull request to `master`, with a weekly burn-in and a single "CI gate" job. The first run found two tests that need LibreOffice on the runner; with it installed, all 513 and 48 pass. **Still to do by hand:** make "CI gate" a required check on `master` in GitHub.
2. ~~Add a unit test for the verdict sentence (N-02): sponsor confirmed / approximate / unverified / overridden, match above and below the advisory line, salary stated and absent, and that none of the wording rates the job. It is small and it guards a safety rule.~~ **Done** (`verdict-sentence.spec.ts`).
3. ~~Add the undo behaviour to SPEC FR-09 and §7.4 ("web only, not an MCP tool"), so the oracle covers it and N-01 can become a requirement.~~ **Done 2026-12-01:** undo is now in SPEC FR-09, §7.4, §8 and acceptance criterion 12. N-01's tests now trace to FR-09 directly; on the next full re-run, fold N-01 into the FR-09 row (it stays FULL).
4. Optional, in order of value: the NFR-05 checks (focus, reduced motion, long text), the FR-08 browser test, then decide whether FR-10's goal evaluation belongs in the app or stays a CLI.
5. If `tests/test_boundaries.py` ever fails, treat it as a prompt to decide, not to edit the test.

## Gate

```
Decision: PASS
Reason:   P0 100% (required 100%); P1 100% (target 90%); overall 82% (min 80%). High-confidence formal oracle. Beyond-SPEC items (N-01..N-04) are informational and all have tests.
Waiver:   none used.
Re-run:   after any SPEC change (add undo first), or when FR-08/FR-10/NFR-05 are addressed.
```
