# Review correction for the first live development comparison

The live run completed all 40 reviews and matched all 20 development payable amounts for both approaches. Its replaced-claim display retained a stale comparison value. This patch fixes that reporting error without changing a payable amount.

Download `Wayfarer_review_fix.zip` into your existing `wayfarer-poc` folder. With the virtual environment active:

```bash
python -m zipfile -e Wayfarer_review_fix.zip .
python Wayfarer_llm_comparison/repair_saved_reviews.py
```

The first command updates the calculator and regression tests in the three existing component folders, updates the LLM tool trace, and adds the repair script. It does not contain source PDFs, credentials or an answer key.

The second command uses the current `outputs/comparison_latest.json` and unchanged `development/data-pack` sources. It writes a NEW `outputs/comparison_latest_review_fixed.json`. The original report is preserved. No model requests are made. If you want to use the exact archived batch file instead, pass it with `--results PATH`.

Expected output includes:

```text
Fixed 2 replaced-claim review row(s).
Payable amounts, original model usage and timings are unchanged. Additional model calls: 0.
```

The script refuses to overwrite an existing output. If that new file already exists, inspect it or choose another new destination with `--output PATH`. It stops if source documents or references changed, or if rebuilding a replacement would change the payment disposition.

For C-0905, the corrected review has:

- Status `replaced`; current amount due `0.00`; link to C-0907.
- Current `difference_sgd` and payable line items `null`, because this submission was replaced.
- `pre_replacement_calculation_sgd` of `480.00` and `pre_replacement_difference_sgd` of `-60.00`, with the complete earlier calculation nested under `pre_replacement`.
- An explicit `claim_replaced` flag.

The earlier S$60 comparison is not proof of a recovery liability. The pack has no payment-release record. The proposed Accounting workflow still needs that record to decide whether any excess was actually transferred.

The fixed copy records `presentation_fix` metadata and preserves the original experiment's code versions, settings, model usage and timing. It is a corrected presentation of that experiment, not a new live-model run. Future runs use the updated calculator directly. Future successful document-read trace events identify the registered document ID; raw model arguments remain outside logs.

Verification before delivery: 55 calculator, reader, runtime, evaluation and repair checks passed across the LLM package. The corrected Python baseline retained all 20 payable amounts. Repairing the uploaded live report corrected both C-0905 rows while preserving all 40 payable amounts, model-call counts, token usage and timings. These are local checks; no new live model requests were made.

Read `development_run_review.md` for the analysis. `live_run_audit.csv` lists the source-consistency checks for each original claim/approach row. The known original replacement display issue is documented separately in the report.

Suggested commit message:

```text
Fix replaced-claim reporting and preserve calculation history
```

Next work: complete the human evidence/flag/action checklist and small human-time trial, then build the morning queue/demo. Keep the reserved claims closed until the software and evaluation protocol are frozen. A second agent is not justified by the current development results.
