# Choose the workspace and demo activation behavior

Parent: [AI engineer maintenance demonstration](../map.md)
Type: grilling
Labels: wayfinder:grilling
Status: resolved
Blocked by: 04, 05

## Question

How should one focused workspace connect investigation, improvement evidence and activation for the demonstration?

## Recommendation

Replace the ten equally prominent destinations with four stages in one workspace:

| Stage | Demonstrable behavior |
| --- | --- |
| Flags | Three seeded reports from historical training failures, with a **Seeded demo feedback** badge and immutable case/source identity. |
| Improve | Original PDF beside recorded original extraction, reviewed expectations and candidate extraction. Show the candidate's change summary and a **Publish candidate** action. |
| Evaluate | Run the frozen twenty-case experiment, inspect before/after amount and field outcomes, costs and timing, and click a citation to return to the relevant source page. |
| Releases | Review evidence and explicitly **Activate for demo**; retain the previous version for rollback and reset. |

The comparison table should distinguish original AI output, later Finance corrections, candidate output, reviewed expected values and source citations. Missing historical fields or rejected provider outputs remain visibly missing. Reuse the existing PDF renderer and reading controls; existing source comparison currently compares two documents rather than two extractions.

Engineer document access needs an inspection interface scoped to the flagged immutable revision. Existing [document reads](../../../poc/wayfarer_poc/review.py) and [original PDF reads](../../../poc/wayfarer_poc/originals.py) require Finance and normally reject stale revisions. Merely reusing their URLs would not make the engineer view work.

Activation should choose the evaluated version for new **demo** processing. It should not rewrite existing claims, Finance corrections, approvals or exports, or silently change shared live intake. Historical claim updates continue through staged reprocessing and Finance adoption. The exact activation scope and reset behavior remain open choices.

## Proposed implementation sequence after agreement

1. Seed and inspect a training flag end to end, including the original PDF and recorded extraction.
2. Register/publish a genuine candidate and run a retained training evaluation without changing Finance data.
3. Add reviewed field labels, metrics and source-to-extraction comparison across the selected training population.
4. Add explicit demo activation, rollback and reset, then rehearse the full presentation path.

These slices were implemented under the user's build authorization. Active demo source inspection follows the release's exact candidate and evaluation identities. Rollback restores the earlier artifact; reset clears seeded feedback and restores historical v1 while retaining immutable evaluation and candidate history. Existing engineering tools remain available under Advanced tools. Public Application and real-server browser checks cover the complete journey, restart/idempotency and mobile accessibility.
