# Original 30 claims: training and retrospective test results

Measured on **19 November 2026**, using the original fictional claim pack and
the existing configured Azure extraction deployment.

| Partition | Claims | Exact amounts correct | Observed accuracy |
| --- | --- | --- | --- |
| Training | 20 | 20 | 100% |
| User-selected retrospective test | 10 | 10 | 100% |

Both partitions meet the observed 99% target. No claims were omitted, failed,
duplicated or abstained; no overpayments or underpayments occurred in either
partition. The scored metric is **exact calculated entitlement per claim**.
These labels do not measure every extracted field, issue precision or recall.

The ten test IDs are **C-0902, C-0903, C-0904, C-0910, C-0913, C-0914, C-0915,
C-0923, C-0925 and C-0926**. The other twenty are training. The only related
claim pair, C-0905/C-0907, is entirely within training. The versioned label-free
manifest is [wayfarer-20-10-v1.json](../eval/partitions/wayfarer-20-10-v1.json).

## What changed

The user selected prompt/extraction-pipeline tuning, rather than model-weight
fine-tuning. The current `azure-workflow-sections-v3` pipeline already achieved
20/20 on the training partition, so it was retained without changing its prompt
or source normalizers. No model weights were trained and no fine-tuning resource
was created. Correct monetary answers were never inserted into inference or
processing as per-claim overrides.

The selected pipeline was frozen before a single live pass over the ten test
claims. Source, partition, processing/provider/evaluator code, configuration and
training-artifact fingerprints are bound to the freeze. Changed prediction
bytes, reports, source/code/configuration or test-start freeze references are
rejected. Missing/failed/duplicate outputs remain wrong in the full denominator.
The original full-source financial authority independently admitted the combined
thirty predictions without changing the recorded split results.

The connected Finance dashboard now defaults to the **30 original C-09xx
claims**. The 400 C-DEMO load fixtures are a separate preserved run. Existing
accounts, drafts, audit records and financial history remain intact. AI Engineer
→ Evaluations shows the actual training/test results separately from controlled
offline fixture jobs. Dollar billing is explicitly unavailable.

## Measured execution

| Measurement | Training | Test | Combined |
| --- | --- | --- | --- |
| Provider requests | 20 | 10 | 30 |
| Automatic retries | 0 | 0 | 0 |
| Service-reported input tokens | 16,906 | 8,530 | 25,436 |
| Service-reported output tokens | 4,115 | 1,643 | 5,758 |
| Inference-loop elapsed time | 65.684 s | 29.261 s | 94.946 s |
| Dollar spend | Unavailable | Unavailable | Unavailable |

All token counts were returned by the service. Pricing was not configured, so
the report does not estimate a dollar cost or call unavailable billing zero.
Document loading, independent scoring and dashboard admission are separate from
these inference timings. Only prepared privacy-minimized fictional passages
were issued; the provider did not receive the checked answer CSV or full PDFs.

## Limits of the result

**This is a retrospective test, not a new unseen holdout.** The original thirty
claims were already used in earlier v1/v2/v3 prompt and parser development. The
new execution preserves the requested partition and freezes before testing,
but cannot undo that earlier exposure.

With ten test claims, one error changes observed accuracy by ten percentage
points. A 10/10 result therefore exceeds an observed 99% threshold but does not
establish 99% reliability on future or real-client claims. Additional unseen,
independently reviewed examples are required for a generalization claim. Fields
and issue detection also need their own independent labels before reporting
extraction accuracy, precision or recall.

The orchestrator accepts only the audited source archive hashes for this
partition. Selecting arbitrary partial claim families is not authority to infer
a missing predecessor. A new corpus requires a family/split audit. The complete
source-bound FinanceHarness remains the authority for monetary admission and
personal approval. There were no automatic Finance approvals or payments.

## Reproduce a fresh run

These commands deliberately make new provider requests. Use a new output folder;
existing prediction, report, attempt and freeze files are never overwritten.
The configured Azure credentials remain in `.env` and are never printed.

```bash
python -m eval.workflow_split prepare --output poc/output/training/new-run
python -m eval.workflow_split infer --output poc/output/training/new-run --split train --extractor azure --allow-external --allow-unpriced
python -m eval.workflow_split score --output poc/output/training/new-run --split train
python -m eval.workflow_split freeze --output poc/output/training/new-run
python -m eval.workflow_split infer --output poc/output/training/new-run --split test --extractor azure --allow-external --allow-unpriced
python -m eval.workflow_split score --output poc/output/training/new-run --split test
python -m eval.workflow_split combine --output poc/output/training/new-run
```

If training misses the target, freezing stops. Review only training diagnostics,
improve the pipeline if justified, and use a fresh run folder. The test command
permits one attempt under the frozen configuration; it must not become a tuning
loop over those ten answers.

## Evidence and verification

- [Measured summary](../eval/results/workflow/user-split-20-10-20261119.json)
- Exact local artifacts: `poc/output/training/wayfarer-20-10-20261119-r1/`
- Full freeze-file SHA256:
  `79e515335a0a742b210863fb61c89448df4d25345b2e704a13b3729a7223c869`
- Fresh offline suite: **556 tests completed successfully; one optional real-SDK
  Drive contract skipped** because it uses its separate setup environment.
- Connected browser suite: **10 checks passed**, including the benchmark's
  synthetic below-target regression and accessibility checks.
- Live model requests used only the selected claims; no retries or weight tuning.

The detailed score reports and checked labels remain outside inference artifact
directories. The tracked summary contains metrics, IDs, hashes and limitations,
not credentials or full source documents.
