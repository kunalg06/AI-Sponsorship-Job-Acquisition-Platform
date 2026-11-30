# PRODUCT.md

**Product:** a local-first workflow for a UK visa-sponsorship job search. One user, one machine, nothing sent on their behalf.
Requirements live in `SPEC.md`; this file records the product goals and the workflow boundaries the UI must respect.

## User
A single job seeker who needs Skilled Worker sponsorship. They paste postings they found themselves, want a fast, honest read on
sponsor status and fit, tailored documents they can review, and a record of what they applied to.

## Goals
1. See at a glance which jobs are worth time: sponsor status, salary as stated, match score, stage.
2. Make anything uncertain unmistakable, so the user decides rather than trusting a guess.
3. Produce tailored Word/PDF documents and drafts quickly, always for review.
4. Keep a trustworthy record of applications and follow-ups.

## Boundaries (the UI must never blur these)
- Nothing is sent, submitted or messaged automatically. Every output is a draft.
- No scraping or fetching of job boards. Jobs come from pasted text or imported digest files; links are references only.
- "Uncertain stays uncertain": missing salary stays blank, an unverified sponsor is shown as unverified, no profile means no score.
- A register match shows a licence exists, not that this role will be sponsored. Not legal advice.
