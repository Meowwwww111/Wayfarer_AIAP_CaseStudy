# Evaluation and evidence

- [Agent development inputs](agent-development): existing development data pack.
- [Agent saved results](agent-results): baseline and comparison outputs; keep individual run IDs for traceability.
- [Agent evaluator](agent-evaluator.py): run through the canonical comparison package with the authorized scoring inputs, following its README.
- [Workflow evaluation](workflow): evaluators, fixtures, partitions, tests and saved `results/`.

The submission compares S1 Agent, S2 Workflow and S3 deterministic baseline. Agent-part also measures a fixed LLM comparator; those results are not S2 results. See [the per-system evidence and comparison plan](../scope/system-comparison.md).

Existing reports cover differing or overlapping development sets and are not a controlled three-way benchmark. Do not add their counts together or label development results as held-out performance. Existing reports are indexed, not regenerated or certified by this organization step. Follow the study guide’s held-out separation rule; no scoring data has been copied here.
