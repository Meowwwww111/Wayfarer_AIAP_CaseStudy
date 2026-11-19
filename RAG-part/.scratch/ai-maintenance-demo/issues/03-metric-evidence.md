# Establish metric and label requirements

Parent: [AI engineer maintenance demonstration](../map.md)
Type: research
Labels: wayfinder:research
Status: resolved
Blocked by: None

## Question

Which requested metrics are supported by existing evidence, and what needs additional reviewed labels?

## Answer

See the authoritative [maintenance evaluation research note](../../../docs/research/2026-11-19-maintenance-evaluation.md).

- Checked amount labels support exact-entitlement accuracy over the twenty training claims, including failures and abstentions in the denominator.
- Field precision and recall need reviewed expected field/value/unit facts. The repository already has fact/citation matching logic to reuse, but the live workflow needs an adapter and corresponding labels.
- Referral, issue, retrieval and field recall are different metrics and must name their scored population. The local engineering fixtures' issue precision and recall are not live field-extraction measurements.
- Provider call/token counts can be observed. Dollar cost requires versioned verified prices for an explicitly labeled estimate, or actual billing evidence; unknown remains unavailable.
- Historical and fresh results must retain separate timing, population, execution and provenance labels. Record a paired comparison only when the source/label/scoring population and relevant execution conditions match.

The proposed acceptance gates remain a product decision in [Choose the demo metrics and target](05-demo-metrics.md).
