# Integrated Wayfarer PoC Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Implement all eleven approved feature categories as one authenticated,
persistent local PoC using the approved Dossier interface.

**Architecture:** A new `poc.wayfarer_poc` application composes the existing
FinanceHarness and adds persistent accounts, feedback, preferences, safe source
views and measured engineering jobs in the same SQLite database. A separate
React application entry uses server data and authority rather than prototype
fixtures or client-owned financial calculations. Existing demo entry points
remain available.

**Tech Stack:** Existing Python/SQLite/Pydantic/openpyxl tooling; pinned
React/TypeScript/Vite/Radix/Lucide and local fonts.

**Spec:** `docs/superpowers/specs/2026-11-18-wayfarer-integrated-poc.md`

## Global Constraints

- User approval already includes implementation: continue without another gate.
- Work in the current shared checkout; isolated new application modules preserve
  the uncommitted harness/front-end work which is the authoritative baseline.
- Preserve all Spec constraints; use only new ignored databases/test artifacts.
- All mutations use stable actor-bound operation keys and optimistic versions.
- All unknown or unmeasured telemetry is explicit, never a fabricated zero.

## Review Focus

- Concurrent source/flag updates: reject stale commands; preserve entered drafts
  and clear personal consent rather than silently retrying a financial action.
- Uncertain responses/restarts: operation replay returns the original receipt,
  including after a report has progressed or a claim has another revision.
- Held/unverified claims: atomic flag-and-return must work without creating a
  payable batch or inventing a calculated amount.
- Engineer job outputs: remain candidates until source/context/revision checks
  and Finance-authorized adoption; existing approvals/exports stay immutable.
- Cross-role/cross-actor requests: enforce role and ownership server-side;
  technical projections/logs exclude full documents and free-text notes.

## Task 1: Shared contracts and trusted application base

**Files:** `poc/wayfarer_poc/{common,application,review,seed}.py`,
`poc/wayfarer_ui/poc/contracts.ts`, and `design/integrated-poc-api.md`.

- [x] Define server-owned AppUser, roles, errors, transaction interfaces and API
  envelopes before assigning dependent implementation.
- [x] Add safe source/provenance records at trusted intake and a fictional
  400-claim initializer with known missing/duplicate/amended examples.
- [x] Implement manifests/content, readiness, duplicate explanations, historical
  calculations, revision diffs and timeline/handoff projections.
- [x] Implement exact single-claim snapshot/decision/export and held-claim
  return, with revision checks and bounded operation recovery.
- [x] Test stale reads, immutable approvals, duplicate family/source behavior,
  authorized source access and accurate export status.

## Task 2: Accounts, feedback and persisted workspace

**Files:** `poc/wayfarer_poc/{auth,feedback,http,__main__}.py` and focused tests.

- [x] Implement private one-time setup and two local role accounts; authenticate
  password/session server-side, rotate/revoke cookies and enforce CSRF/origin.
- [x] Add versioned flags with immutable server snapshots and append-only events.
  Implement New/Investigating/Confirmed/Fixing/Verified/Dismissed with required
  notes and successful version-bound evaluation evidence for verification.
- [x] Make report+return one transaction, including held claims, and test replay.
- [x] Persist actor-scoped preferences, queue/panel contexts and revision-bound
  drafts; never persist approval consent.
- [x] Serve only allowed built assets and map routes to permission-checked APIs.
- [x] Test authentication/revocation, role denials, stale flags, owner isolation,
  restart persistence, duplicate submissions and interrupted-operation replay.

## Task 3: Measured engineering tools

**Files:** `poc/wayfarer_poc/engineering.py`, controlled local runner/datasets and
focused tests.

- [x] Persist configurations, explicitly classified/frozen datasets, jobs,
  results, candidates and observed timing/usage with immutable provenance.
- [x] Execute current/candidate local comparisons and shadow jobs; compute
  confusion matrices and before/after results from labeled cases only.
- [x] Support root-cause filtering/grouping and verified-case follow-up.
- [x] Stage affected-claim reprocessing; require fresh source/context/revision
  checks and Finance authority before appending/validating a new revision.
- [x] Expose pending-first counts, processing/cost trends, model/policy/dataset
  context and minimized activity/privacy diagnostics.
- [x] Test actual job execution, measured timing, unchanged financial state in
  shadow, frozen dataset reuse, unknown usage/billing and stale candidate denial.

## Task 4: Connected approved UI

**Files:** `poc/wayfarer_ui/poc/*`, shared source-view component and build script.

- [x] Implement setup/login/logout with server-provided user and capabilities;
  remove demo authority selection from the connected application.
- [x] Connect persistent Finance queue, context, drafts, flags, exact personal
  decisions/recovery and export handoff to the authoritative APIs.
- [x] Implement zoom/fit/compare/source links/readiness, saved document position,
  amendment/duplicate/stale indicators, timeline, density/text/keyboard controls.
- [x] Connect engineer tiles, full lifecycle/reproduction, panel context, measured
  comparisons/shadow/reprocess and datasets; open badges into pending work.
- [x] Test role flows, saved/retry states, both themes, Finance scroll isolation,
  required confirmation, compact layouts and accessible controls.

## Task 5: Integrated delivery

- [x] Run focused Python tests, existing harness regression, TypeScript/build
  and disposable browser/API acceptance including a server restart.
- [x] Perform independent security/financial-authority and UX review; resolve
  material findings and rerun affected checks only.
- [x] Write category-to-feature/test inventory, limits and run/setup guide.
- [x] Start the new private PoC, open its protected setup/login view through the
  VS Code browser bridge, and report measured completion/boundaries.
