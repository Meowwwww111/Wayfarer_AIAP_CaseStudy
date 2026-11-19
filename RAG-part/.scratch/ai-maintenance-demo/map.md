# AI engineer maintenance demonstration

Labels: wayfinder:map
Status: charted; product choices remain open

## Destination

A buildable design for a guided AI engineer demonstration: investigate seeded flags on the existing twenty training claims, compare original evidence with extractions, publish an improved candidate, evaluate it, and activate it for the demo. Preserve an explicit distinction between recorded evidence and a new execution.

## Notes

- User scope: "make up fake flags from the 20 questions in the train set then run the workflow, its a demo to show the tuning of new system works".
- This is a Matt Pocock Wayfinder decision map, with domain modeling and research. It is planning; application functionality has not been changed.
- Local Markdown is the map's tracker. Child decisions live in [issues](issues/), one file per question. A decision becomes available when all entries in its `Blocked by` line are resolved.
- Read [the glossary](../../CONTEXT.md) for the difference between a candidate version and a reprocessing candidate.
- All UI and release behavior in open decisions is proposed, rather than approved scope. Once choices are settled, synthesize a specification and propose implementation slices using Matt Pocock's to-spec and to-tickets workflows.

## Decisions so far

- [Use twenty training claims with seeded demo feedback](issues/01-training-demo-scope.md) — the user selected a training demonstration rather than a new unseen qualification exercise.
- [Establish genuine historical failure evidence](issues/02-historical-failure-evidence.md) — recorded training results are v1 17/20, v2 19/20 and v3 20/20; three real v1 failures support the seeded-report story.
- [Establish metric and label requirements](issues/03-metric-evidence.md) — amount labels support amount accuracy; field recall and precision require separate reviewed expectations; historical usage cannot be reassigned to a different population.

## Not yet specified

- The end-to-end implementation slices and their acceptance tests, after the candidate workflow, metric coverage and screen flow are chosen.
- The minimum reviewed field labels needed for the selected demo cases and the proposed recall population.
- Presentation duration, live service failure behavior and whether a clearly labeled replay is available during the demonstration.
- Exact reset behavior for repeated presentations and the storage lifetime of demo-only versions and feedback.

## Out of scope

- Unseen generalization or production 99% reliability claims from this twenty-case training demonstration.
- Rerunning or tuning against the ten retrospective test cases as part of this workflow.
- Model-weight fine-tuning, an infrastructure deployment platform, or a general question-answering product, unless the user expands the design.
- Invented scores, token usage, costs, or fabricated provider replies.
- Automatic changes to existing Finance decisions, approvals, exports or payments.
