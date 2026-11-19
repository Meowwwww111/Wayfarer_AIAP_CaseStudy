# User-approved 20/10 claim development split

The user specified ten test IDs and the remaining twenty original fictional
claims for training. The user explicitly selected **Tune prompts and extraction
pipeline** rather than model-weight fine-tuning. Proceed without another gate.

Use the original thirty-claim source bundle, not the 400 generated C-DEMO UI
load-test claims. The checked answers never enter inference or monetary rules.
The existing v3 Azure extractor and deterministic money/approval authority stay
in place. Measure the current pipeline on training first; change prompts/parsers
using training diagnostics only if needed to meet the observed 99% target.
Freeze the chosen code, prompt, model configuration, partition and training
predictions before generating/scoring the test ten once. Never tune from the
test results. No per-claim amount overrides or answer lookups in processing.

The corpus has already been used in v1/v2/v3 development, so the fixed ten-case
test is explicitly retrospective and not an independent unseen holdout. Report
exact claim-level entitlement accuracy and denominators, failures/abstentions,
usage/attempts, missing/extra outputs, source/freeze hashes and limitations.
Ten claim outcomes have 10-percentage-point granularity; 10/10 exceeds an
observed 99% target but does not establish 99% population reliability. Do not
claim field accuracy/recall from a CSV containing only entitlement labels.

Training and test documents must be selected before PDF reads/inference;
partition labels into separate evaluator-only files, with test labels gated by
the final freeze. The only related tour family, C-0905/C-0907, is wholly in the
training partition; no cross-partition context is needed. Existing finite errors,
safe projections/citations, exact Decimal calculations, no retries and bounded
provider requests remain. Use the existing configured deployment and the user's
earlier authorization for inexpensive unpriced live synthetic-data tests; no
credential values or endpoint secrets are logged and unknown dollar spend stays
unknown. No fine-tuning upload/job, email or payment is performed.

Publish honest measured reports and import independently checked frozen
predictions for the original thirty into the connected PoC. Make those thirty
the default Finance view while preserving the prior 400-claim run, existing
accounts, approvals, drafts and histories. Register development/test metadata
without falsely labeling the test independent. Do not overwrite source archives,
`.env`, original reference labels or prior evaluation artifacts.
