# Wayfarer Automated Workflow Implementation Plan

> **For agentic workers:** Use the task contracts below and test-first implementation. Independent modules may be implemented concurrently; one final independent review checks integration.

**Goal:** Run the supplied fictional claims through batch extraction, deterministic calculations, human demo review/approval, spreadsheet export and exact amount evaluation.

**Architecture:** Add poc/wayfarer_workflow beside the existing AI package. A label-free pack adapter and pure rules feed a local persistent workflow and loopback dashboard. A separate evaluator loads checked answers only after prediction creation.

**Tech Stack:** Python 3.14, existing pypdf/Pydantic/httpx, SQLite and HTTP/CSV/ZIP/XML standard library; no new dependencies.

**Spec:** docs/superpowers/specs/2026-11-18-wayfarer-workflow-design.md

## Global Constraints

- Preserve preexisting eval/results/fixture-evaluation.json modifications and legacy contracts.
- Use the fictional pack only; no Accounting integration/payment action.
- No checked answers in processing inputs; no passenger-table/passport text in projections or outputs.
- Exact decimal amounts, unknowns remain blocked, explicit demo human approval.
- Default offline/no provider spend; optional Azure uses explicit operator flags and bounded calls.

## Review Focus

- Replaced/duplicate claims and Ops overrides cannot silently duplicate payable totals.
- Wrong evidence scope, missing fields and unsupported values block calculations.
- Labels are evaluator-only and all failures remain in the denominator.
- Material changes invalidate approval; stale snapshots cannot export.
- HTTP mutations require local origin/session protection; synthetic identity remains visible.

### Task 1: Label-free pack adapter

Files: poc/wayfarer_workflow/pack.py; eval/tests/test_workflow_pack.py.
Interface: load_pack(path) -> dict with metadata, policy, claims. Claims include normalized days/region/hr_status, scheduled_departure, rooming_guests, claimed_amount, Ops overrides, replaces_claim_id, citations, safe sections and input_fingerprint. Policy includes daily_rates by AS/AU/EU and staff/freelancer, midnight_amount, large_group_amount, version.
- [x] Write tests for foreign-key joins, monetary text, header-only manifest extraction, missing docs, replacements and label-free input; observe failures.
- [x] Implement bounded archive/directory reads, reference parsing and text-layer projections; run owned tests.

### Task 2: Pure rules and batch reconciliation

Files: poc/wayfarer_workflow/rules.py; eval/tests/test_workflow_rules.py.
Interfaces: calculate_claim(claim, policy, *, superseded_by=None) -> dict; calculate_batch(claims, policy) -> list[dict]. Result includes claim_id, tour_code, status, claimed_amount, calculated_amount, delta, line_items, reasons, citations and input_fingerprint.
- [x] Write independent boundary fixtures (00:00/05:59/06:00,30/31 guests,Ops overrides,corrections,unknowns); observe failures.
- [x] Implement Decimal rules with explicit ReviewReady/NeedsInformation/Superseded outcomes and safe discrepancy reasons; run owned tests.

### Task 3: Independent amount scorer

Files: eval/workflow.py; eval/tests/test_workflow_eval.py.
Interfaces: load_expected_amounts(path) -> dict[str,str]; score_amounts(predictions, expected, *, target="0.99") -> dict. CLI --predictions --data-pack --output.
- [x] Write failures/abstentions/duplicates/cent precision tests; observe failures.
- [x] Implement exact-cent metrics, observed target, labelled development limitations and frozen prediction/source fingerprints; run owned tests.

### Task 4: Local harness, review and export

Files: poc/wayfarer_workflow/store.py, dashboard.py, __main__.py, optional azure.py; eval/tests/test_workflow_store.py and test_workflow_cli.py.
Interfaces: SQLite WorkflowStore imports calculated batches, exposes queue/detail, creates immutable snapshots, approves by explicit demo actor+version, exports approved unchanged snapshots. CLI run --data-pack --output-dir; serve --state --port; score via separate evaluator.
- [x] Write stale-approval,blocked-approval,duplicate-import,export-before-approval and CLI tests; observe failures.
- [x] Implement transactional state, safe local spreadsheet, loopback dashboard and explicit demo approval.
- [x] Verify the full pack independently of labels, freeze predictions, run separate scorer and preserve the first observed report.

### Task 5: Verify and document

- [x] Run legacy and new unittest suites, end-to-end batch/scoring/approval/export and browser/HTTP checks.
- [x] Obtain independent review, fix material findings with regression tests.
- [x] Update README and handoff with reproducible commands, observed metrics and remaining production/client limitations.

## Observed completion

318 unittest checks passed. Final frozen default and actual Azure v3 full runs each matched30/30 exact checked amounts; original AI26/30 and28/30 runs remain preserved. Targeted4-case diagnostics were not presented as a full benchmark. Source-conditioned model fields eliminated unsupported unamended Ops outputs. Independent review findings were reproduced and fixed: conflicting material values, explicit replacement IDs, field-specific correction blockers and parser diagnostic leakage. Local HTTP guards, JavaScript syntax and temporary full-batch approval/export were checked; visual browser inspection was unavailable. All scored results precede human correction and use fictional development data. See eval/results/workflow/comparison.json and verification.json.
