# Choose the demo metrics and target

Parent: [AI engineer maintenance demonstration](../map.md)
Type: grilling
Labels: wayfinder:grilling
Status: resolved
Blocked by: 01, 03

## Question

Which quantities should the demo score, and what exactly must reach the requested 99% target?

## Recommendation

Show separate cards for exact amount accuracy, field precision, field recall, failed cases, provider calls/tokens, candidate inference time and available estimated token cost. Place actual case outcomes beside aggregate metrics so fixes and regressions can be inspected.

- **Amount accuracy**: correct exact-cent outcomes / all twenty training claims. On twenty claims, one error costs five percentage points; meeting a 99% observed target requires 20/20.
- **Field precision**: correct extracted facts / emitted facts, using agreed exact-match and unit-normalization rules.
- **Field recall**: correct required facts / all reviewed expected required facts. Display field coverage and support; label a smaller reviewed subset as such.
- **Unknown values**: distinguish reviewed unknowns, missed required values, absent labels and provider failures.
- **Cost**: present a priced token estimate only when reviewed rates are configured. Baseline training-only historical cost and comparable latency remain unavailable.

Label the experiment **Training demo — 20 cases**. A target badge describes the observed named metric, rather than claiming performance on unseen questions. Existing monetary answer labels cannot supply field or issue truth automatically.

## Implementation ruling

Include all twenty cases: 64 positive field facts and 56 explicitly absent fields were reviewed against fictional source evidence independently of candidate outputs. Display developer-review provenance and distinguish it from independent client acceptance. Demo activation requires 99% amount accuracy, field precision and recall with no failed/duplicate/extra cases. Optional host-configured token prices yield an explicitly labeled frozen estimate; actual billing stays unavailable.
