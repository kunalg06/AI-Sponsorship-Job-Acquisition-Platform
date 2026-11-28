# Implementation Approach
## AI Sponsorship Job Acquisition Platform

**Purpose:** This document explains how to use `SPEC.md` to evolve the existing application safely. It is a companion to `SPEC.md`, not a replacement for it.

## 1. Source-of-truth documents

Use the documents in this order:

1. `SPEC.md` — target product behaviour, architecture, scope, constraints, migration phases and acceptance criteria.
2. `SKILL.md` — development method: plan, make small reversible changes, verify, and report.
3. Existing repository and its instructions — source of truth for what is currently implemented. Inspect the code and tests rather than assuming the specification describes the current state.

The existing application is the starting point. `SPEC.md` is the target. The goal is an incremental migration, not a greenfield rewrite.

## 2. Non-negotiable migration principles

- Preserve working business logic and existing user workflows wherever practical.
- Do not rewrite a module just because the target architecture uses FastAPI or Next.js.
- Keep the four existing SQLite databases separate: `sponsors.db`, `jobs.db`, `profile.db`, and `roadmap.db`.
- Locate and back up the real database files before any operation that could change them.
- Do not merge, migrate, delete, overwrite, or reset user data without explicit approval.
- Keep existing CLI and MCP entry points working unless a separately reviewed change is required.
- Keep external actions under user control: no automatic applications, message sending, publishing, or account connections.
- Do not introduce multi-agent orchestration in V1. Use deterministic Python workflows and selective LLM assistance as specified in `SPEC.md`.
- Do not deploy to Vercel during local development. Revisit deployment only after local acceptance.

## 3. Phase 0 — inspect before changing anything

Phase 0 is read-only. Do not implement features or modify the repository during this phase.

1. Read `SPEC.md`, `SKILL.md`, repository instructions (such as `CLAUDE.md`), and relevant README files.
2. Inventory the repository structure, entry points, modules, dependencies, configuration and tests.
3. Trace the current workflows and identify which modules implement each capability.
4. Locate the four SQLite databases and inspect their schemas without changing their contents.
5. Identify generated-document locations, secrets/configuration files, and backup requirements. Do not expose secret values in reports.
6. Inspect existing MCP tools and their callers.
7. Run the existing test suite and record the baseline result. If tests cannot run, report the exact reason.
8. Map each relevant `SPEC.md` requirement to existing code, partial implementation, or a genuine gap.

Produce a gap-analysis report containing:

- Requirement / capability
- Current implementation and file/module locations
- Reusable code
- Required adaptation
- Missing functionality
- Dependencies and callers
- Data or compatibility risks
- Tests available and tests needed
- Recommended migration order

**Stop after Phase 0.** Present the inventory, test baseline, database locations/schema summary, risks and gap analysis. Do not start Phase 1 until the user has reviewed the findings and explicitly asked to continue.

## 4. Incremental implementation after Phase 0

Once Phase 0 findings are reviewed:

1. Work in the phase order defined in `SPEC.md`, adjusting only when repository evidence requires it.
2. Implement one small, reversible change at a time.
3. Before changing a module, read the module, its tests, and at least one caller/consumer.
4. Prefer adapters and service-layer wrappers around existing functions over duplicating or rewriting business logic.
5. Keep the current application usable during migration where practical.
6. Add or update tests with each change.
7. Run focused tests after each step, then the full regression suite at each phase boundary.
8. Record migration decisions, changed files, test results and known limitations.
9. If a change risks data loss, compatibility breakage, external side effects, or requires a new user decision, stop and explain the risk before proceeding.

## 5. Definition of done for each phase

A phase is complete only when:

- Its exit criteria in `SPEC.md` are met.
- Relevant tests or build checks have actually been run.
- Existing functionality affected by the change has been regression-tested.
- No unapproved database or external-service changes occurred.
- The result, evidence, failures and remaining limitations are reported clearly.

Do not describe code as working merely because it was written or reviewed. Distinguish implemented, tested, and verified behaviour.

## 6. First instruction for the coding assistant

Start with Phase 0 only. Inspect the existing project and produce the gap analysis described above. Make no code, configuration, dependency, database, or deployment changes. Stop and wait for review before implementing anything.

---

**Relationship to `SPEC.md`:** If this document and `SPEC.md` appear to conflict, `SPEC.md` governs product scope and target architecture. This document governs the safe migration workflow. Repository instructions govern existing code conventions until inspection establishes otherwise. Never resolve a conflict by silently discarding existing functionality or data.
