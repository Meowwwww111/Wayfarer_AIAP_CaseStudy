# Wayfarer — three-system inventory and comparison

Draft • 19 November 2026

## Three systems within deliverable 2

The team is submitting **one Wayfarer project with three systems**, stored in **two source directories**. The three-system comparison is the team's chosen approach to the PoC deliverable; it is not an additional study-guide deliverable.

| System | Contributor, as confirmed by the project owner | Canonical implementation | Role |
| --- | --- | --- | --- |
| S1 — Agent-based system | Agent contributor (friend) | `Agent-part/wayfarer-poc/Wayfarer_llm_comparison/`, `--approach agent` | Model selects permitted evidence tools; Python validates facts and calculates entitlement. |
| S2 — Workflow-based application | Workflow contributor (requesting teammate) | `Workflow-part/` | Programmed intake/extraction/validation flow, Finance review, consent, export and recovery. |
| S3 — Deterministic Python baseline | Baseline contributor (other friend) | `Agent-part/wayfarer-poc/Wayfarer_baseline/` | Document readers and explicit rules calculate without an LLM or agent. |

Contributor names are not recorded here; replace role labels with agreed names before submission. System ownership comes from the project owner's clarification, not inferred Git authorship.

**Naming distinction:** `Wayfarer_llm_comparison --approach workflow` is an additional fixed LLM comparator inside S1's experiment. It is **not S2**, and its 20-case timing/token results must not be attributed to the Workflow contributor's application. S3 is ordinary deterministic software; “no workflow” means no LLM-workflow system, not an absence of programmed steps.

Agent-part's review viewer is supporting tooling, not a fourth submitted system. S1/S3 prepare reviews; the S2 approval/export controls are not automatically available in S1/S3. The three systems are alternatives to compare, not three proven connected production services.

## Evidence by system

| System / experiment | Existing evidence | What the evidence establishes |
| --- | --- | --- |
| S1 agent | `Agent-part/wayfarer-poc/Wayfarer_review_fix/development_run_review.md`; `outputs/comparison_latest_review_fixed.json` | Review report records 20/20 development payable amounts for the agent; 182 request attempts, median 17.13s. Human complete-review assessment and verified dollar cost remain unknown. |
| S2 Workflow application | `Workflow-part/eval/results/workflow/comparison.json`; `design/claim-split-evaluation.md`; harness evidence | Extraction benchmark: deterministic 30/30; Azure v1 26/30, v2 28/30, v3 30/30. Later 20/20 + 10/10 retrospective replay. Application controls have separate integration evidence. |
| S3 Python baseline | `Agent-part/wayfarer-poc/Wayfarer_baseline/README.md`; `outputs/baseline_results.json` | README reports 20 matched development amounts; saved output has 19 ready and one replaced, zero model calls. No approval/payment execution. |
| Extra fixed LLM comparator in Agent-part | Same development review report as S1, `--approach workflow` | 20/20 development payable amounts; 20 request attempts, median 2.56s. This is a paired experiment with S1, not a measurement of S2. |

These are saved results, not reruns for this document. Amount correctness does not establish citation quality or full human-review usefulness. The S2 deterministic baseline is a benchmark variant in S2's own pipeline; do not relabel it as the separately implemented S3 without equivalence evidence.

## What each contributor should provide

1. Implementation and dependency/setup instructions with an exact working directory.
2. One reproducible run path, configuration/version record and normal plus exception example.
3. Frozen outputs and evaluation reports: expected count, correct amounts, failures/referrals, evidence support and limitations.
4. Calls, tokens, processing time, priced/unknown costs and human checking time, with units and scope.
5. Boundary statement: what the system prepares, what a human approves and what is not implemented.

## Fair comparison still needed

Existing 20-case and 30-case reports are not a controlled three-way benchmark. Agree one permitted case set and policy version, an independent expected-answer source, grouped revisions, identical scoring and matched hardware/provider conditions where applicable. Score the shared entitlement/evidence task for all three systems, then assess S2-only approval/export features separately rather than counting missing features as amount errors. Include warm/cold setup, retries, failures and human effort explicitly.

Retain the original reports; create a clearly versioned consolidated report only after the agreed runs. Mark unavailable measurements as unavailable. Preserve a genuinely unseen set with a custodian for qualification; retrospective partitions cannot become unseen by renaming them. No new runs, labels or model calls were created by this documentation update.

## Run references

From `Agent-part/wayfarer-poc`, after installing the relevant package requirements:

```bash
python Wayfarer_baseline/run_baseline.py
```

S1 model run (requires configured provider, sends permitted evidence and may incur cost):

```bash
python Wayfarer_llm_comparison/run_comparison.py --approach agent --all-development
```

The optional fixed LLM comparator uses `--approach workflow` in that same command. For S2, use the separate setup and startup commands in `handover.md` and `Workflow-part/design/integrated-poc.md`. Review saved results without a provider call when only preparing documentation.
