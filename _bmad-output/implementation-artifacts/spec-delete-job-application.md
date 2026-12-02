---
title: 'Delete a job application (applied, discarded or generated) from the Jobs section'
type: 'feature'
created: '2026-12-02'
status: 'done'
baseline_commit: '5733e35af918665e79cdf0b128ffa5d18c1861ad'
review_loop_iteration: 0
context:
  - '{project-root}/_bmad-output/project-context.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** A job can never be removed from the app. `jobs.delete_job` is unused and deletes only the `jobs` row, so a delete would orphan its document, contact and outreach rows and leave its files on disk. Ids are reused (`INTEGER PRIMARY KEY`), so an orphan would attach to the next job.

**Approach:** One web-only action that permanently deletes a job together with everything attached to it (generated-document, outreach and contact rows, and their files under the generated folder), behind an explicit confirmation that is stronger for an applied job, and leaves one audit row.

## Boundaries & Constraints

**Always:** Hard delete, irreversible, said plainly in the confirmation. Confirmation lists what goes. Removing files comes first and a file that cannot be removed aborts with nothing in the database changed; then one transaction removes the job's rows and writes the audit row. Only paths inside `Settings.generated_dir` are ever removed. An applied job needs its company name (or, with no company, its job title) typed to confirm, enforced by the API as well as the UI. The audit row keeps job id, company, title, applied status and date, and deletion time, never posting text or documents.

**Ask First:** Bulk or multi-select delete; moving files to a trash folder instead of erasing; any change to what `delete_job` or auto-expiry (`JOBS_TTL_DAYS`) already do.

**Never:** Expose delete through MCP (same rule as undo). Touch `cv/my-resume`, `profile.db`, `sponsors.db` or `roadmap.db`. Offer undo of a delete. Add DELETE to CORS (the action is a POST, like `/api/applications/{id}/action`).

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Delete non-applied job | Discarded, undecided or generated job, no confirm text | 200 `{deleted, job_id, company_name, job_title, files_removed}`; job, document, outreach and contact rows gone; job folder and outreach folder gone; one audit row | N/A |
| Applied, right text | `confirm_text` matches company (trimmed, case-insensitive) | Same as above; audit row holds `applied_at` | N/A |
| Applied, wrong or missing text | Applied job | 409 `confirmation_required`; nothing changed | UI keeps the control open |
| Unknown id | No such job | 404 | UI shows the error |
| File cannot be removed | e.g. `.docx` open in Word | 409 retryable, names the file; database unchanged | Retrying after closing it completes the delete |
| Files already missing | Rows exist, files do not | 200, `files_removed` counts only what existed | N/A |
| Row path outside generated dir | Tampered `generated_documents.path` | That path is not touched; the rows are still removed | Skipped silently |
| Id reuse | Newest job deleted, new job pasted | New job has no documents, outreach or contacts | N/A |

</frozen-after-approval>

## Code Map

- `src/mcp_server/tools.py` -- audit schema (`_AUDIT_SCHEMA`, `_record_audit`, `undo_application`); web-only helpers live here, not registered as tools
- `src/services/documents.py` -- `_job_folder`, `_outreach_path`, `document_file`, `_conn`; owns file layout under `generated_dir`
- `src/api/app.py` -- routes and request models; `_translate` maps `IntakeError`
- `src/jobs/db.py` -- `delete_job` (jobs row only; do not call it for app deletes)
- `frontend/src/lib/api.ts` -- `post` helper; `frontend/src/components/job-actions.tsx` -- inline confirm pattern to match
- `frontend/src/app/jobs/page.tsx`, `frontend/src/app/jobs/[id]/page.tsx` -- list rows and detail page
- `tests/test_api.py`, `tests/test_documents_workflow.py`, `tests/test_mcp_tools.py`, `tests/test_mcp_server.py`, `frontend/e2e/`

## Tasks & Acceptance

**Execution:**
- [x] `src/mcp_server/tools.py` -- add nullable audit columns `company_name`, `job_title`, `applied_at`; add `record_job_deletion(conn, job)` that inserts a `delete` audit row on the caller's connection without committing; do not register a tool -- keeps one audit trail
- [x] `src/services/documents.py` -- add `delete_job_application(settings, job_id, confirm_text=None)` -- files first, then one transaction -- implements the matrix
- [x] `src/jobs/db.py` -- docstring on `delete_job` warning it leaves related rows -- prevents misuse
- [x] `src/api/app.py` -- `POST /api/jobs/{job_id}/delete` with a request model; 404 and 409 mapping -- web-only entry
- [x] `frontend/src/lib/api.ts`, `frontend/src/components/delete-job.tsx` -- `deleteJob` client and one inline confirm control used in both places -- no duplicated logic
- [x] `frontend/src/app/jobs/page.tsx`, `frontend/src/app/jobs/[id]/page.tsx` -- add the control to each list row and the detail page; list reloads, detail returns to `/jobs`
- [x] `tests/test_documents_workflow.py`, `tests/test_api.py`, `tests/test_mcp_tools.py`, `tests/test_mcp_server.py`, `frontend/e2e/delete-job.spec.ts` -- cover every matrix row; assert the MCP tool list is unchanged
- [x] `_bmad-output/project-context.md`, `SPEC.md` FR-09 -- one-line rule (web only, not MCP, permanent, applied job needs typed confirmation)

**Acceptance Criteria:**
- Given a job with generated documents, outreach drafts and a contact, when it is deleted, then no row in `jobs`, `generated_documents`, `outreach_messages` or `contacts` references it and no file for it remains under `generated_dir`.
- Given an applied job, when the request carries no matching `confirm_text`, then the response is 409 and a database and file snapshot taken before and after are identical.
- Given a delete, when it succeeds, then `mcp_audit_log` has exactly one new `delete` row with the job's company, title and status, and its text contains no posting or document content.
- Given the MCP server, when its tools are listed, then they are the same four as before.
- Given the UI, when Delete is chosen on a list row or the detail page, then nothing is removed until the confirm step is accepted, and Cancel leaves the job in place.

## Design Notes

Why files before the rows: a database-first delete that then fails on a locked `.docx` leaves files under a folder named after a reused id; files first costs only a retry. The write lock is taken before anything is checked and held until the commit, so nothing (applied/undo, a generation finishing) can change the job in between, and a failed file removal rolls back with nothing written. Only folders are ever removed, never a file named by a stored row: directly inside `generated_dir` and named `*-job{id}` (found from the current name, from document-row paths, and by name so a folder left under an old company or title is found), plus `generated_dir/outreach/job{id}-*`; anything that resolves outside is ignored. Generation re-checks that the job still exists after its model calls and before its rows are written. A re-pasted or re-imported posting is accepted again afterwards, because the fingerprint row is gone; that is expected.

## Verification

**Commands:**
- `PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider` -- expected: all pass (baseline 564)
- `npm --prefix frontend run typecheck` -- expected: no errors
- `npm --prefix frontend run test:e2e -- delete-job.spec.ts` -- expected: passes if browsers are installed; else report it as not run

**Manual checks (if no CLI):**
- On a throwaway job, confirm the list row and detail page each ask first, an applied job asks for the company name, and the folder under `data/tailored cv/` is gone afterwards.

## Suggested Review Order

**The delete itself (start here)**

- One write lock first, then files, then every row and the audit row in one commit; a failure rolls back.
  [`documents.py:573`](../../src/services/documents.py#L573)

- Which folders may be removed: only `*-job<id>` under the output folder, never a stored file path.
  [`documents.py:507`](../../src/services/documents.py#L507)

- Folder removal: clears Windows read-only flags, and a locked file gives a retryable message.
  [`documents.py:551`](../../src/services/documents.py#L551)

- What an applied job's typed confirmation is, and how it is compared (spacing, case, accents).
  [`documents.py:492`](../../src/services/documents.py#L492)

**Race with document generation**

- Generation re-checks the job after its model calls, so a delete during them leaves no files.
  [`documents.py:269`](../../src/services/documents.py#L269)

**API and audit trail**

- Web-only POST route; only `JobNotFound` becomes a 404.
  [`app.py:223`](../../src/api/app.py#L223)

- Confirmation text limit, now 1000 characters.
  [`app.py:85`](../../src/api/app.py#L85)

- Audit row written on the caller's transaction, so it exists only if the delete does.
  [`tools.py:88`](../../src/mcp_server/tools.py#L88)

- Old job-row-only delete now warns not to use it; it leaves related rows behind.
  [`db.py:147`](../../src/jobs/db.py#L147)

**Interface**

- The shared confirm step: typed confirmation, stale-state recovery, already-deleted handled as success.
  [`delete-job.tsx:24`](../../frontend/src/components/delete-job.tsx#L24)

- Detail-page button that returns focus when cancelled.
  [`delete-job.tsx:94`](../../frontend/src/components/delete-job.tsx#L94)

- List rows: confirm row, focus handling and the announced "Deleted" note.
  [`page.tsx:236`](../../frontend/src/app/jobs/page.tsx#L236)

- Detail page section that returns to the list after deleting.
  [`page.tsx:239`](../../frontend/src/app/jobs/%5Bid%5D/page.tsx#L239)

- The API error now carries its category and status so the panel can react.
  [`api.ts:17`](../../frontend/src/lib/api.ts#L17)

**Tests**

- Service tests: rows, files, audit, locked and read-only files, id reuse, lock, generation race.
  [`test_documents_workflow.py:497`](../../tests/test_documents_workflow.py#L497)

- API tests: confirmation, post-only route, lookup bug is not a 404.
  [`test_api.py:330`](../../tests/test_api.py#L330)

- Browser tests: confirm, typed confirmation, stale state, already deleted.
  [`delete-job.spec.ts:19`](../../frontend/e2e/delete-job.spec.ts#L19)
