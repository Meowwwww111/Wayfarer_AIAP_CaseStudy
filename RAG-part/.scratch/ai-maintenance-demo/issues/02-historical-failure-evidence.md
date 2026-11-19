# Establish genuine historical failure evidence

Parent: [AI engineer maintenance demonstration](../map.md)
Type: research
Labels: wayfinder:research
Status: resolved
Blocked by: None

## Question

Can seeded reports use actual retained training failures, without inventing an error in the current successful system?

## Answer

Filtering the retained report case rows to the twenty training IDs gives:

| Recorded version | Exact final amounts | Failed training cases |
| --- | --- | --- |
| Azure v1 | 17/20 (85%) | C-0911, C-0916, C-0927 |
| Azure v2 | 19/20 (95%) | C-0912 |
| Azure v3 | 20/20 (100%) | None |

Primary evidence: [v1 score report](../../../eval/results/workflow/azure-v1.json), [v2 score report](../../../eval/results/workflow/azure-v2.json), [v3 score report](../../../eval/results/workflow/azure-v3.json), [training partition](../../../eval/partitions/wayfarer-20-10-v1.json).

The recommended report seeds are:

- C-0911: the recorded baseline missed the scheduled departure and abstained. The source manifest's `STD 0000` supports the later `00:00` extraction.
- C-0916: recorded `AI_INVALID_MODEL_OUTPUT`, with null model fields and an abstention. The source has an Ops-amended daily rate; its interpretation is a useful investigation focus.
- C-0927: recorded `AI_INVALID_MODEL_OUTPUT`, with null model fields and an abstention. The source has Ops-amended rate and total information.

For the last two cases, the retained error code alone does not establish the exact original rejection cause. Report text should request investigation instead of asserting a root cause already proved.

Use a visible **Seeded demo feedback** label and **Recorded historical Azure v1** baseline label. The original v1 executable configuration is not fully retained; its source inventory lists hashes rather than an executable archive. Its provider configuration fingerprint is unavailable. A live reproduction of v1 is therefore not established.

Original v1 usage totals cover thirty cases. Training-only baseline cost and comparable per-case latency are unavailable and must not be derived from the full-corpus totals. A new candidate execution must display its actual outcome, even if it fails, ties or regresses.
