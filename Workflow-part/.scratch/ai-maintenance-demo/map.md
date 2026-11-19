# AI engineer maintenance demonstration

Labels: wayfinder:map
Status: implemented and verified

## Destination

A buildable design for a guided AI engineer demonstration: investigate seeded flags on the existing twenty training claims, compare original evidence with extractions, publish an improved candidate, evaluate it, and activate it for the demo. Preserve an explicit distinction between recorded evidence and a new execution.

## Notes

- User scope: "make up fake flags from the 20 questions in the train set then run the workflow, its a demo to show the tuning of new system works".
- This Matt Pocock Wayfinder map led to the user-authorized implementation. See the [implemented workflow and setup](../../design/ai-maintenance-demo.md) and [completed implementation plan](../../docs/superpowers/plans/2026-11-19-ai-maintenance-demo.md).
- Local Markdown is the map's tracker. Child decisions live in [issues](issues/), one file per question. A decision becomes available when all entries in its `Blocked by` line are resolved.
- Read [the glossary](../../CONTEXT.md) for the difference between a candidate version and a reprocessing candidate.
- Implementation rulings are identified as such in the resolved decisions and plan; they are engineering choices under the user's build authorization rather than quotations of user preferences.

## Decisions so far

- [Use twenty training claims with seeded demo feedback](issues/01-training-demo-scope.md) — the user selected a training demonstration rather than a new unseen qualification exercise.
- [Establish genuine historical failure evidence](issues/02-historical-failure-evidence.md) — recorded training results are v1 17/20, v2 19/20 and v3 20/20; three real v1 failures support the seeded-report story.
- [Establish metric and label requirements](issues/03-metric-evidence.md) — amount labels support amount accuracy; field recall and precision require separate reviewed expectations; historical usage cannot be reassigned to a different population.
- [Choose how the engineer publishes and runs a candidate](issues/04-candidate-workflow.md) — prepared v3 registration, optional effective prompt additions, explicit recorded replay or enabled live execution.
- [Choose the demo metrics and target](issues/05-demo-metrics.md) — all twenty cases have fictional source-reviewed field references; the demo gates amount accuracy, field precision and recall at 99%.
- [Choose the workspace and demo activation behavior](issues/06-workspace-and-demo-activation.md) — four stages, active-artifact source inspection, demo-only activation, rollback and reset.

## Future refinements

- Larger unseen corpora, additional extraction fields and production acceptance require their own scope and reviewed labels.
- Infrastructure rollout and retention automation remain outside this training demonstration.

## Out of scope

- Unseen generalization or production 99% reliability claims from this twenty-case training demonstration.
- Rerunning or tuning against the ten retrospective test cases as part of this workflow.
- Model-weight fine-tuning, an infrastructure deployment platform, or a general question-answering product, unless the user expands the design.
- Invented scores, token usage, costs, or fabricated provider replies.
- Automatic changes to existing Finance decisions, approvals, exports or payments.
