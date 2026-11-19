# Architecture and design

- [Workflow](workflow): integrated PoC architecture, API, contracts, intake, Finance review, payment workflow and evaluation boundaries.
- [Agent comparison](agent-comparison.md): shared tools and the baseline/fixed-workflow/agent approaches.
- [Agent review notes](agent-review-notes.md): development review findings and fixes.

Keep architecture source files and exported images here or in the linked canonical design directory. Existing document-relative links are best followed from the original workstream paths.

## Three-system overview and S2 architecture

- [Three-system comparison map](diagrams/systems-overview.svg) / [PNG](diagrams/systems-overview.png). This maps alternatives and a planned shared evaluation, not an integrated runtime.
- [S2 Workflow system context](diagrams/context.svg) / [PNG](diagrams/context.png).
- [S2 Workflow container view](diagrams/container.svg) / [PNG](diagrams/container.png).

Editable SVG sources and exported PNGs are rebuilt by `scripts/build_deliverable_drafts.py`. The S2 diagrams separate the Workflow application from provider and Accounting boundaries. S1 and S3 are separate implementations; their inventory and evidence are in [system-comparison.md](../scope/system-comparison.md).
