# AI Maintenance Demo Implementation Plan

> **For agentic workers:** Use the implementation workflow and verify public API behavior and the browser journey. Record progress below.

**Goal:** Replace the engineer's ten-card landing page with a working training maintenance journey: seeded feedback, original evidence comparison, immutable candidates, evaluated results and demo-only activation.

**Architecture:** A maintenance service owns isolated SQLite demo tables and frozen training evidence. Existing Finance data and live intake remain untouched. A focused React workspace consumes authenticated maintenance APIs; the original engineering tools remain available under an advanced-tools action.

**Tech Stack:** Existing Python/SQLite HTTP service, React/TypeScript, PDF.js and Playwright; no new dependencies.

**Spec:** `.scratch/ai-maintenance-demo/map.md` and the user-approved workflow in the conversation. User authorized implementation with “lets build this”.

## Global Constraints

- Training IDs only: the fixed twenty training claims; no new test-case inference.
- Three persistent, explicitly seeded reports: C-0911, C-0916, C-0927.
- Historical v1 baseline is a recorded replay, not a freshly executed model. Its training amount accuracy is 17/20.
- Recorded v3 replay is labeled recorded; a live evaluation reports actual results and never falls back silently.
- Field metrics use developer-reviewed fictional reference labels with visible provenance, not expected values copied from candidate outputs.
- Unknown cost/timing stays unavailable. Financial tables and shared live intake are not mutated.
- POST commands use the existing actor-owned idempotent operation receipts. Engineer document access is limited to the frozen training evidence.
- Candidate activation affects the isolated demo only; retain rollback and restart persistence.

## Review Focus

- Source IDs and document paths outside the training bundle must be rejected.
- Replayed data must not be displayed as newly generated results or accept effective prompt edits.
- Failed/incomplete evaluations and stale release versions must not activate.
- Candidate inference must receive source-only material, never expected labels.
- Lost responses and repeated requests must not duplicate provider calls or releases.

## Public interface

- GET `maintenance`: overview with `dataset`, `baseline`, `flags`, `candidates`, `evaluations`, `release`, `activity`, `live_available`.
- GET `maintenance-case?claim_id&job_id`: `claim_id`, `flag`, `documents`, `fields`, `baseline_amount`, `candidate_amount`, `expected_amount`.
- GET `maintenance-document?claim_id&document_id`: original PDF bytes, scoped to the frozen training source.
- POST `maintenance/seed`: idempotently seed three reports.
- POST `maintenance/flag`: `flag_id`, `state`, `note` updates the demo investigation.
- POST `maintenance/candidate`: `label`, `change_note`, optional `prompt_addendum` publishes an immutable prepared v3 candidate, with effective prompt digest.
- POST `maintenance/evaluate`: `candidate_id`, `mode` (`replay` or `live`) returns an evaluation with `job_id`; live execution is asynchronous and explicitly enabled at host startup.
- POST `maintenance/activate`: `job_id`, `expected_generation` atomically activates a passing evaluated candidate for the isolated demo.
- POST `maintenance/rollback`: `expected_generation` restores the previous demo version.
- POST `maintenance/reset`: resets only demo reports/releases for rehearsal; retains immutable candidate/evaluation history.

## Task 1: Frozen evidence and field references

- [x] Create `poc/wayfarer_poc/maintenance_data.py`, a training-only immutable JSON evidence artifact and tests.
- [x] Verify baseline 17/20 and recorded candidate 20/20 using actual retained predictions.
- [x] Review expected model-owned fields against source passages; retain explicit provenance and zero-denominator behavior.
- [x] Resolve original PDF bytes from the trusted archive without arbitrary path access.

## Task 2: Maintenance service and HTTP integration

- [x] Implement `poc/wayfarer_poc/maintenance.py` with persistent demo state and source comparison.
- [x] Test roles, training scope, command replay/conflicts, live failures, metrics and release conflicts at the public Application interface.
- [x] Wire Application initialization, HTTP routes and explicit `--maintenance-live` configuration.
- [x] Add optional effective instructions to the live extractor without changing existing default behavior.

## Task 3: Focused workspace

- [x] Build `MaintenanceWorkspace.tsx` and scoped styles with Flags, Improve, Evaluate and Releases.
- [x] Reuse the original PDF renderer with source/candidate/expected comparison and page citations.
- [x] Implement seed, investigate, publish, evaluate, activate, rollback and rehearsal reset.
- [x] Preserve advanced engineering tools through an explicit secondary action.
- [x] Add browser coverage for the complete persisted journey, replay labeling, source access, metrics and mobile overflow.

## Task 4: Verify and review

- [x] Build and typecheck the connected app.
- [x] Run targeted maintenance checks, existing affected suites, then the complete Python suite once.
- [x] Run the complete maintenance browser journey and appropriate existing regression cases.
- [x] Review specification and code quality independently; resolve material findings.
- [x] Document exact live/replay setup and user click path.

## Progress

- Implementation started in the existing `RAG+Code-workflow` checkout. The user's project relocation into `RAG-part` is preserved; feature changes will not stage unrelated relocated files.
- Ruling: prepared v3 registration is the default; optional additional instructions are real versioned prompt edits and require live evaluation. Recorded replay is an explicit presentation mode.
- Ruling: six-field references were reviewed against source evidence for all twenty claims. The 64 positive facts support precision/recall; 56 reviewed nulls are reported separately.
- Ruling: activation selects an evaluated artifact for isolated demo inspection, not shared intake or infrastructure deployment. A replay release remains a replay release.
- Ruling: reset returns to an explicit seed action, clears demo reports and restores historical v1 while preserving immutable candidate/evaluation history.
- Initial independent review identified and fixed restart receipt rescheduling, effective configuration drift, fresh-candidate replay compatibility, hidden unsuccessful results, active-release comparison and release evaluation identity.
- Final verification: 662 Python checks completed successfully with one optional skip; all 22 browser scenarios passed, including desktop/mobile accessibility and overflow, Finance regressions, persisted receipts and the complete maintenance journey. No model requests were made by verification.
- Runtime: updated demo responds on port 8881 using existing accounts, with live maintenance evaluations enabled but initiated only by an explicit engineer action. The separate existing intake server continues its configured work.
