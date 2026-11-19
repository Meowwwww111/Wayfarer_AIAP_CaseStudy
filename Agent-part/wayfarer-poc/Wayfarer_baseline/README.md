# Wayfarer: automatic readers and a plain-Python baseline

This is the next step after the shared-calculator demo. It reads all 20 development claims from their PDFs, finds the hotel's printed guest total and explicit Ops amendments, links an explicit correction to the earlier submission, and prepares Finance reviews. No hotel counts or claim-specific answers are manually supplied.

This version makes **zero model calls**. It is an additional simple baseline for the project. The planned fixed LLM workflow and single agent are still to be built and compared using the same shared tools. Keep this baseline's results: they help us decide whether an LLM adds enough value for these documents.

## Run in Coder

Download `Wayfarer_baseline.zip` into your existing `wayfarer-poc` folder, alongside `development` and `outputs`. Open the terminal in that folder. Run:

```bash
source .venv/bin/activate
python -m zipfile -e Wayfarer_baseline.zip .
python -m pip install -r Wayfarer_baseline/requirements.txt
python Wayfarer_baseline/run_baseline.py
```

It uses `development/data-pack` by default. The earlier ZIPs and files can stay where they are. This package contains its own copy of the shared components and does not require the earlier manifest JSON. It reads the permitted flight fields again directly through the protected manifest reader.

Expected first line:

```text
Plain-Python baseline: claims, hotel counts and Ops notes read from PDFs. No model calls.
```

There should be 20 claim results: **19 ready for review and one replaced**. Key examples:

```text
C-0901: SGD 350.00 (ready_for_review)
C-0905: SGD 0.00 (replaced)
C-0907: SGD 480.00 (ready_for_review)
C-0917: SGD 950.00 (ready_for_review)
```

The last line says that 20 reviews were saved and Finance approval is still required.

Open `outputs/baseline_results.json` in VS Code. Each run also saves a separate file with its run ID, preserving previous runs. The result contains amounts, differences, document roles, source pages/coordinates, source-file hashes, reference versions, code hashes, installed dependency versions and elapsed time. It contains no passenger table or full PDF text.

`ready_for_review` means the amount has been prepared for Finance. It does not approve the claim or release money. `model_cost_usd` is zero because no model is called; infrastructure and officer time are not measured by that field.

## What changed from the last demo

| Before | Now |
| --- | --- |
| Two manually configured claim examples | All 20 development claims read from PDFs |
| Manually supplied hotel counts | Printed hotel guest totals, with page and coordinates |
| Manually supplied Ops amendments | Explicit status, rate and total annotations read from claims |
| Caller responsible for proving a source supports a fact | Registered evidence checked against candidate values, document roles and pages |
| No automatic replacement linking | Explicit replacement instruction matched to the earlier claim's sent date and tour |

The application reads tour assignments, HR, the master rate sheet and the two rule files from the input folder. It never reads an answer key. The Python rules implement the supplied policy and the case-free Finance supplement; they do not interpret future policy changes automatically. Policy changes require review of these rules.

## Amount checks already completed

Local development verification produced:

- Correct payable amounts: **20/20** against the separate development key.
- Correct claimed amounts: **20/20**, including the two claims with line items but no written total.
- Correct tour codes: **20/20**.
- Statuses: 19 ready for review; one earlier submission replaced.
- Automated checks: **32 passed** — 27 calculator/evidence tests and five manifest-reader tests.

These are development results, after inspecting the development document formats. They are not an estimate of performance on new layouts or final-test results. This step did not open reserved final-test inputs or labels. The earlier planning review's answer-key exposure remains a limitation of the overall split; do not describe the reserved set as wholly unseen.

The scorer is separate. If you already have `Wayfarer_scoring_only.zip` in `wayfarer-poc`, you can verify the development amounts with:

```bash
python Wayfarer_baseline/score_development.py --scoring-zip Wayfarer_scoring_only.zip
```

It reads only the fixed ZIP member `development/checked_claims.csv` and writes `outputs/development_score.json`. Keep this scoring ZIP outside `development/data-pack`. Do not extract the final-test key or supply scoring files to an LLM.

## Checks and limits

The readers were written for the supplied development layouts. They refer unfamiliar layouts, conflicting facts and unclear correction links for review. They use printed group totals, not room capacity, passenger counts or a sum of table rows. Eligible extras are calculated even when the claimant left them out.

A recognised manifest is read only within its flight heading. Its raw text, passenger rows and passport fields do not enter the review output. Other PDFs are read locally; only typed findings, source references and coordinates are exported. The sensitive-content detector covers the passport pattern in this pack. It is not a general detector for every passport format or arbitrary future files.

The hotel document supplied in each claim folder is treated as the first-hotel rooming list under the data-pack convention. This version has no independent hotel-itinerary register to prove that it is the first hotel.

**Boarding passes are checked for document presence only.** Finance still needs to inspect identity, travel dates and the outbound and return journeys. Claimant identity beyond the authoritative tour-to-leader assignment also requires officer inspection. Amount accuracy alone does not establish that all supporting evidence is valid.

Missing required files or an unreadable hotel total leave the final amount pending while preserving supported line items. Unknown document roles or conflicting tour codes require manual review. A failed claim with an identifiable tour also blocks other submissions for that tour, while unrelated claims continue. If a failed claim's tour cannot be identified, the batch's duplicate check cannot be completed; the other calculations are retained as components but their final amounts remain pending review.

The source validator rejects a candidate that changes a registered amount, count, time, page, source role or document identity. This proves consistency with the registered reader's findings. It does not independently prove that the original document is authentic or that the reader is correct. The same validator can be reused by the later workflow and agent.

## Run the automated checks

From `wayfarer-poc`:

```bash
cd Wayfarer_baseline
python -m unittest discover -s tests -v
python -m unittest discover -s . -p 'test_manifest_reader.py' -v
cd ..
```

The tests use synthetic documents and facts. They cover midnight/group boundaries, missing evidence, Ops overrides, replacements, unsupported precision, conflicting documents, invented sources, path isolation and sensitive manifest content. No final-test inputs are needed.

## Files

- `run_baseline.py`: fixed, local reader-to-calculator pipeline and review output.
- `wayfarer_core/evidence.py`: document registration, protected reading, typed extraction, evidence validation and replacement linking.
- `wayfarer_core/references.py`: tour, HR and rate-sheet lookups.
- `wayfarer_core/calculation.py`: strict candidate schemas and decimal allowance calculations.
- `manifest_reader.py`: permitted outbound flight fields from the six known development layouts.
- `score_development.py`: separate development-only scoring.
- `tests/` and `test_manifest_reader.py`: synthetic regression and protection checks.

Next: add the fixed LLM workflow and bounded single agent using these shared tools, configure the approved endpoint in Coder, and measure their additional value. Keep the ten reserved final-test claims closed until the comparison is frozen.
