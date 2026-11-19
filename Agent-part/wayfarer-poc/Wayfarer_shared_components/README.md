# Wayfarer shared references and calculator

This package adds tour/HR lookups, rate-sheet reading and deterministic allowance calculations to the development reader. Both the fixed workflow and the single agent will use these shared components.

## Run from your existing wayfarer-poc folder

Upload `Wayfarer_shared_components.zip` into the folder containing `development` and `outputs`. Activate your existing virtual environment, then run:

```bash
source .venv/bin/activate
python -m zipfile -e Wayfarer_shared_components.zip .
python -m pip install -r Wayfarer_shared_components/requirements.txt
python Wayfarer_shared_components/run_shared_demo.py
```

Expected output:

```text
Development demo: hotel counts and Ops notes are supplied manually.
C-0901: daily 350.00, flight extra 0.00, group extra 0.00, total SGD 350.00 (ready_for_review)
C-0917: daily 950.00, flight extra 0.00, group extra 0.00, total SGD 950.00 (ready_for_review)
Missing guest count: final amount pending; supported daily allowance retained.
Saved shared calculator demo results.
```

Open `outputs/shared_calculator_demo.json` for the calculation, reference rows/cells and flags. `difference_sgd` is entitlement minus amount claimed. A positive value means Finance owes more than the leader requested. The missing-count example has an unknown final amount while retaining independently supported line items.

## What the demo inputs mean

Flight facts come from your previously generated `outputs/permitted_flight_details.json`. Tour days, region, assigned leader, HR status and normal daily rates come from the supplied reference files.

The two cases are development examples already discussed during planning. The demo supplies their claimed amounts, hotel guest totals and explicit Ops notes manually in `run_shared_demo.py`. They are documented input fixtures. The later workflow will extract and validate those facts from the PDFs. This demonstration checks reference joins and Finance’s calculation rules. The reserved final-test files and scoring keys are outside this demo.

The calculator checks the input schema and required evidence references. A caller must establish that a reference points to the correct document role and supports the asserted fact before it is used for a real review. Checking that a path exists, or providing a valid page number, does not establish factual support. The shared evidence validator and model extraction are later parts of the application.

## Shared components

- `wayfarer_core/references.py` reads tour assignments, HR records and rate-sheet cells, checks normal status/rates and identifies reference-file versions. Amounts use decimal arithmetic and reject unsupported precision.
- `wayfarer_core/calculation.py` defines strict Pydantic candidate-input schemas. It applies both extras, preserves explicit Ops overrides, flags differences, distinguishes missing inputs from zero entitlement and supports an explicitly evidenced replacement.
- `manifest_reader.py` contains the existing reader updated to use `import pymupdf as fitz`, addressing the warning from the newer PyMuPDF installed in Coder.

Use the updated reader with:

```bash
python Wayfarer_shared_components/manifest_reader.py --claims development/data-pack/claims --output outputs/permitted_flight_details.json
```

## Run the regression checks

From the project folder:

```bash
cd Wayfarer_shared_components
python -m unittest discover -s tests -v
python -m unittest discover -s . -p 'test_manifest_reader.py' -v
cd ..
```

The 11 calculator tests use explicit synthetic facts. They check midnight boundaries, the group threshold, unclaimed extras, missing evidence, Ops status/rate/total amendments, corrections, invalid schema fields and invalid monetary values. Five focused manifest-reader tests are also included.

Local verification also looked up all 19 development tours and confirmed the updated import produced identical results for all 20 development manifests. The two real development examples returned the known amounts, and the missing-hotel-count example remained pending. These checks are component evidence. End-to-end application quality and the final comparison remain to be measured.

The dependency ranges support setup. Save the actual installed versions with the frozen evaluation configuration.
