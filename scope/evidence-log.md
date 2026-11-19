# Evidence log — Wayfarer draft
19 November 2026. Summaries are paraphrases. Historical reports are not new measurements. Owners below are proposed review roles, not recorded approvals.

| ID | Observation and classification | Source | Limit and follow-up |
| --- | --- | --- | --- |
| E01 | Reported discovery: ~4-week payment delay, 1-week ambition, submission within 30 days, possible twice-monthly payments, evidence-finding burden | Workflow-part/design/evidence/claim-processing-meeting.pdf; 02:23–03:56, 05:07–09:50, 12:49–14:06 | Transcript is stakeholder testimony, not timestamped operational measurement. Sponsor/Accounting confirm timing boundary. |
| E02 | Recorded open decisions: policy, authority, data, provider, Accounting, evaluation and operations | Workflow-part/scope/person-1-open-questions.md | Contains historical restrictions and later updates; use current evidence and session authorization. Proposed role owners; dates unagreed. |
| E03 | Saved Agent baseline: 20 results, 19 ready, 1 replaced, 0 model calls; README reports 20 matched amounts | Agent-part/wayfarer-poc/outputs/baseline_results.json; Wayfarer_baseline/README.md | Exposed development evidence. Review statuses are not human approvals. |
| E04 | Saved corrected comparison: 20 claims × 2 approaches, 40 completed; deterministic replacement-reporting correction, no model rerun | Agent-part/wayfarer-poc/outputs/comparison_latest_review_fixed.json | Completion is not an accuracy score. Independent human review remains required. |
| E05 | Saved Workflow benchmark: baseline 30/30; Azure v1 26/30, v2 28/30, v3 30/30 | Workflow-part/eval/results/workflow/comparison.json | Same exposed fictional pack; independent_holdout=false; provider spend null. |
| E06 | Documented local application and control implementation | Workflow-part/design/integrated-poc.md; Workflow-part/scope/harness-traceability.md | Historical test counts differ by snapshot; no current suite rerun claimed. Local accounts are not organizational identity qualification. |
| E07 | Documented later split: 20/20 training, 10/10 retrospective test; 25,436 input/5,758 output tokens; 94.946s | Workflow-part/design/claim-split-evaluation.md | Previously exposed claims, no model-weight training, no verified dollar prices. |
| E08 | Published deliverables and presentation instructions; grading rubric explicitly undisclosed | Workflow-part/study-guide/content/section0.html; day1-scoping.html; day2-delivery.html; day2-diagrams.html | Requirements checklist is not an official scoring rubric. |

| E09 | Brief: ~300 claims/month, peak ~450, 3 Finance officers; original request for zero-touch agentic payment | Workflow-part/study-guide/content/day1-usecases.html#s1-uc2 | Fictional brief figures, not a measured operating baseline; discovery clarifies the approval boundary. |

| E10 | Development review reports S1 agent and its fixed comparator each matched 20/20 payable amounts; 182 vs 20 attempts; medians 17.13s vs 2.56s | Agent-part/wayfarer-poc/Wayfarer_review_fix/development_run_review.md | Saved development review; fixed comparator is not S2; human complete-review assessment/cost unknown. |
| E11 | Team submission has three systems: friend’s agent, requesting teammate’s Workflow, other friend’s non-LLM baseline | Project-owner clarification in this working session, 19 November 2026; implementation mapping checked against package READMEs and orchestration.py/run_baseline.py | Team organization, not inferred code authorship; contributor names pending. |

## Draft decisions and changes
D01: prefer deterministic authority and compare model alternatives; source E03–E06; proposed recommendation, not sponsor ratification.
D02: separate receipt/review improvement from overall trip-end-to-payment ambition; source E01; requires sponsor agreement.
D03: label the 20/10 split retrospective and require prospective unseen qualification; source E07.
D05: clarify three submitted systems across two directories; distinguish Agent-part’s fixed comparator from S2 and retain per-system evidence boundaries. Source E10/E11.
D04: draft gates, economics and role assignments are explicit proposals; no approval or measured saving inferred.

## Follow-up register
Sponsor/Finance: confirm metrics, baseline, critical errors, sample size and thresholds before qualification.
IT/privacy: authorize real inputs, processing boundary and provider terms before real-data use.
Accounting: validate workbook/import and release evidence before live handoff.
Evaluation custodian: preserve an untouched representative set before prospective qualification.
Team: review the drafts, demonstrate exception handling, import the deck into Google Slides and rehearse before submission. Named people and committed dates remain unconfirmed.
