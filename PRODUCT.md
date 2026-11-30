# Product

<!-- impeccable:product-schema 1 -->

Requirements live in `SPEC.md`; this file records the product goals and the workflow boundaries the UI must respect.

## Platform

web

## Users

A single job seeker who needs UK Skilled Worker sponsorship, using the app on their own machine. They paste postings they found
themselves, want a fast, honest read on sponsor status and fit, tailored documents they can review, and a record of what they
applied to. One user, one machine; it is not shared and nothing leaves the machine.

## Product Purpose

A local-first workflow for a UK visa-sponsorship job search. It optimises for interview rate, not application count, by helping
the user decide quickly which jobs are worth time and by producing drafts they review.

Goals:
1. See at a glance which jobs are worth time: sponsor status, salary as stated, match score, stage.
2. Make anything uncertain unmistakable, so the user decides rather than trusting a guess.
3. Produce tailored Word/PDF documents and drafts quickly, always for review.
4. Keep a trustworthy record of applications and follow-ups.

## Positioning

Honest uncertainty. Sponsor status, salary and match are shown exactly as known: an unverified sponsor stays unverified, a
missing salary stays blank, no profile means no score, and a register match shows that a licence exists, not that this role will
be sponsored. A tool that guesses to look decisive could not truthfully make this claim.

## Operating Context

- Jobs arrive only as pasted text or imported digest files; links are references. No scraping or fetching of job boards.
- A local model (Ollama) extracts fields, scores matches and drafts documents; the UK gov.uk sponsor register is imported as a CSV
  into a local lookup.
- The user uploads their own CV on the Profile page; tailored resumes and cover letters are written as Word and PDF files to a
  local folder.
- Applications are marked by the user ("I applied"), with day 3/7/14 follow-up reminders that are never auto-sent.
- Runs locally via `start.ps1`; `data/*.db` is the single durable copy of the data.

## Capabilities and Constraints

Boundaries the UI must never blur:
- Nothing is sent, submitted or messaged automatically. Every output is a draft.
- "Uncertain stays uncertain" (see Positioning).
- Not legal advice.

Sponsor, salary and match results come from the backend; the UI presents values and never invents them.

## Evidence on Hand

- Real data lives in the local `data/` databases and the user's own CV; browser tests run against a seeded throwaway copy
  (`frontend/e2e/support/seed.py`).
- Absences future work must not fabricate: no usage analytics, no testimonials, no other users or customers.

## Product Principles

1. Uncertainty is shown, never smoothed over.
2. The user decides and acts; the app drafts and records.
3. What needs attention comes before what is merely healthy or complete.
4. Local and private by default; no hidden network behaviour.

## Accessibility & Inclusion

No standard beyond the rules already in `DESIGN.md`: 4.5:1 text contrast, visible focus, keyboard reachable, targets of at least
36 px (44 px on touch), status as text plus icon, `prefers-reduced-motion` respected.
