---
title: 'Warn when a job advert says it will not sponsor'
type: 'feature'
created: '2026-12-02'
status: 'done'
review_loop_iteration: 0
baseline_commit: 'a8c4f1a2759601f42c8ab91eda55ab88aa64d013'
context:
  - '{project-root}/_bmad-output/project-context.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** The sponsor check only looks the company up in the register. A licensed employer whose advert says it will not sponsor the role still shows "Register match" and goes through document generation, wasting an application.

**Approach:** A fixed list of phrases is matched against the stored posting text, with no model call. A match is shown as a warning that quotes the sentence, on the job page and as a badge in the job lists.

## Boundaries & Constraints

**Always:** Two levels. `refused`: the text says sponsorship is not offered. `right_to_work`: the text asks for an existing right to work and offers no sponsorship anywhere. Every warning quotes the matched sentence(s) from the posting, so the user judges it. Computed from `raw_text` on every read, so existing jobs are covered with no migration or re-run. The register verdict, sponsor override, match score and workflow stage are unchanged. Absence of a warning is never presented as "will sponsor".

**Ask First:** Blocking or disabling document generation or "applied"; changing workflow stage or unresolved items; adding any third level (e.g. security clearance, nationality).

**Never:** Model or network calls; storing the result in a new column; editing the posting text; new MCP tools or fields; claiming eligibility.

## I/O & Edge-Case Matrix

| Scenario | Posting text | Expected |
|----------|--------------|----------|
| Plain refusal | "we're unable to provide visa sponsorship at this time"; "not able to sponsor Skilled Worker visa applications"; "is not sponsoring UK visas"; "No work visa can be provided"; "No visa sponsorship"; "Sponsorship is not available"; "DOES NOT SPONSOR THIS ROLE" | `refused`, sentence quoted |
| Refuses applicants who need it | "not able to consider candidates who ... require sponsorship"; "must be able to work in the UK without sponsorship" | `refused` |
| Requirement only | "must already ... hold full, unrestricted Right to Work in the UK"; "Eligible to work in the United Kingdom." | `right_to_work` |
| Requirement with an alternative | "right to work in the UK or meet the applicable sponsorship requirements"; "right to work or a visa ... (we can sponsor a Skilled Worker visa)" | none |
| Offer | "We are able to offer visa sponsorship"; "Visa sponsorship: Yes"; "We do sponsor visas!" | none |
| Partial caveat | "we aren't able to successfully sponsor visas for every role and every candidate" | none |
| Offer and a refusal together | "We do sponsor visas." plus "We are not able to sponsor visas for fellows." | `refused`, quoting the refusal so the user sees its scope |
| Unrelated "sponsor" | "proud sponsor of the London Marathon"; "sponsor-facing outputs"; "Check Sponsorship Now" | none |
| Typography | curly apostrophes, markdown `*` and `\` escapes, line-broken bullets, any case | same result as plain text |
| Empty text | null or blank | none |

</frozen-after-approval>

## Code Map

- `src/jobs/sponsorship_statement.py` -- new; pure function from posting text to `{level, sentences}` or None
- `src/services/jobs.py` -- `list_jobs` and `job_detail` read models
- `src/services/documents.py` -- `recent_applications` read model used by "Recently applied" (`frontend/src/components/recent-applied.tsx`)
- `frontend/src/lib/api.ts` -- `JobRow`, `JobDetail` types
- `frontend/src/components/verdicts.tsx` -- badges shown beside `SponsorBadge`
- `frontend/src/app/jobs/page.tsx`, `frontend/src/app/jobs/[id]/page.tsx`, `frontend/src/components/dashboard-summary.tsx` -- where jobs are listed and shown
- `frontend/e2e/` -- browser tests; `delete-job.spec.ts` shows how a spec adds and removes its own job

## Tasks & Acceptance

**Execution:**
- [x] `src/jobs/sponsorship_statement.py` -- phrase lists and sentence splitting; module docstring says why and what it cannot detect -- one auditable place
- [x] `tests/test_sponsorship_statement.py` -- one case per matrix row, using the quoted wording
- [x] `src/services/jobs.py` -- add `sponsorship_statement` to `job_detail` and a level-only `sponsorship_flag` to `list_jobs` rows (posting text not added to list payloads) -- covers existing jobs
- [x] `frontend/src/lib/api.ts`, `frontend/src/components/verdicts.tsx` -- types and an `AdvertBadge` (text label, not colour alone)
- [x] `frontend/src/app/jobs/[id]/page.tsx` -- callout above "Needs your review" with the quoted sentences; the verdict sentence and summary badges mention it
- [x] `frontend/src/app/jobs/page.tsx`, `frontend/src/components/dashboard-summary.tsx` -- badge beside the sponsor badge
- [x] `tests/test_api.py`, `frontend/e2e/sponsorship-warning.spec.ts`, `frontend/playwright.config.ts` -- read models and visible warning
- [x] `SPEC.md` FR-04, `_bmad-output/project-context.md`, `deferred-work.md` -- record the rule; mark the 2026-08-24 entry done

**Acceptance Criteria:**
- Given a licensed employer whose posting refuses sponsorship, when the job page opens, then both "Register match" and the refusal warning with its sentence are visible.
- Given a job stored before this change, when it is listed or opened, then it carries the warning without a re-run.
- Given any warning, when documents are generated or the job is marked applied, then both still work.

## Design Notes

The register says whether a licence exists; the advert says whether this role uses it. They are shown side by side and never merged. Phrase matching will miss unusual wording; the page keeps the existing "a licence is not a promise" disclaimer. A false warning is cheap (the quoted sentence settles it), so refusals are not suppressed by an offer elsewhere.

Right-to-work applicants who already hold permission may not care about `right_to_work`; it is worded as a requirement, not a refusal, with the warn tone rather than the danger tone used for `refused`.

## Verification

**Commands:**
- `PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider` -- all pass (baseline 592)
- `npm --prefix frontend run typecheck` -- no errors
- `npm --prefix frontend run test:e2e` -- all pass

**Manual checks:**
- Run the function over `data/jobs.db` and the backup `data/jobs.db.rescue-20260824T174119Z` (read only) and inspect every hit and every sentence mentioning visas that was not hit.

## Verification Results

2026-12-02, after the review fixes: 716 pytest, 55 Playwright and `tsc --noEmit` all pass. Read-only run over `data/jobs.db` (4 jobs): no warnings. Over the 113 jobs in `data/jobs.db.rescue-20260824T174119Z`: 7 `refused`, 2 `right_to_work`, each sentence read and correct. The patterns were adjusted against that backup, so it is not an independent measure of accuracy.

## Suggested Review Order

**The detector (start here)**

- How one sentence is read: refusal, then caveat or offer, then requirement.
  [`sponsorship_statement.py:156`](../../src/jobs/sponsorship_statement.py#L156)

- Whole-posting rule: any refusal wins; a requirement is silenced by an offer.
  [`sponsorship_statement.py:180`](../../src/jobs/sponsorship_statement.py#L180)

- Refusal phrases; only listed words may sit between negation and "sponsor".
  [`sponsorship_statement.py:36`](../../src/jobs/sponsorship_statement.py#L36)

- Caveats, offers and requirements that decide when to stay quiet.
  [`sponsorship_statement.py:71`](../../src/jobs/sponsorship_statement.py#L71)

- Hard-wrapped lines and split field answers are joined before matching.
  [`sponsorship_statement.py:114`](../../src/jobs/sponsorship_statement.py#L114)

**Read models**

- List rows swap posting text for the level only; nothing is stored.
  [`jobs.py:339`](../../src/services/jobs.py#L339)

- Job detail carries the level and quoted sentences.
  [`jobs.py:381`](../../src/services/jobs.py#L381)

- "Recently applied" gets the same flag.
  [`documents.py:142`](../../src/services/documents.py#L142)

**Interface**

- Callout wording, including the note for imported sheet rows.
  [`page.tsx:161`](../../frontend/src/app/jobs/%5Bid%5D/page.tsx#L161)

- The next-step line points to a refusal first.
  [`page.tsx:120`](../../frontend/src/app/jobs/%5Bid%5D/page.tsx#L120)

- Badge shown beside, never instead of, the register result.
  [`verdicts.tsx:45`](../../frontend/src/components/verdicts.tsx#L45)

**Tests**

- Sentences the review reproduced as wrong, now pinned.
  [`test_sponsorship_statement.py:158`](../../tests/test_sponsorship_statement.py#L158)

- Existing jobs carry the warning; stage and review items unchanged.
  [`test_api.py:382`](../../tests/test_api.py#L382)

- Browser view of the warning and badges.
  [`sponsorship-warning.spec.ts:23`](../../frontend/e2e/sponsorship-warning.spec.ts#L23)
