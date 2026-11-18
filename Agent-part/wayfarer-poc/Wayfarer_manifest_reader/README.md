# Wayfarer manifest reader

The reader prepares flight evidence for the model and the Finance screen. It recognises the six airline layouts in the development pack, reads the flight heading on page 1 and writes a small JSON record containing the tour, flight, outbound date, airports, scheduled departure and source references.

Each returned field comes from a named pattern in a bounded heading region. The output schema limits what is returned. The example runs locally using PyMuPDF and needs no model credentials.

## Use it in Coder

1. Extract this ZIP into your project. It creates the folder `Wayfarer_manifest_reader`.
2. Extract `Wayfarer_development_inputs.zip` into a sibling folder named `development`. The claims will be under `development/data-pack/claims`.
3. Open a terminal in the parent project folder and run the following commands.

```bash
python -m pip install -r Wayfarer_manifest_reader/requirements.txt
python Wayfarer_manifest_reader/manifest_reader.py --claims development/data-pack/claims --output outputs/permitted_flight_details.json
```

The second command prepares one record per development claim. It prints a count of successful and review-needed results. Read `outputs/permitted_flight_details.json` to inspect the results.

The included `development_flight_details.json` is the output already generated from the 20 development claims. Treat any copies you regenerate as the current results for your files.

## What goes to the model

For Lim’s development claim, the important fields are the outbound scheduled time, its date, the airports, tour code and source page. The JSON also labels the time basis as scheduled and the time zone as Asia/Singapore. The model-facing fields include no traveller table, passport fields, guest names or birth dates.

The `evidence` entries identify page 1 and the bounding rectangle of the heading row supporting each field. Coordinates are PDF points in PyMuPDF’s top-left page coordinate system. Some rows contain several flight fields. The app can display the typed findings with those references. It should expose permitted excerpts when displaying evidence from a manifest.

## Connect it to the future agent

Both the fixed workflow and the single agent can use the same function.

```python
from pathlib import Path
from manifest_reader import process_claim

flight_evidence = process_claim(Path("development/data-pack/claims/C-0917"))
```

Call this from code with `manifest_reader.py` on Python’s import path. Pass the returned dictionary to the model. An unfamiliar, missing, ambiguous or unreadable manifest returns `needs_manual_review` and a fixed reason code. That result supplies the next action for the officer.

The larger application still needs its other tools, claim calculations, review screen and evaluation. This reader covers manifest flight evidence only. Store and display its selected fields, and route other documents through their appropriate readers.

## Checks performed

- Processed all 20 development claim folders successfully, covering all six airline layouts. The two copies of the same tour’s manifest remain separate claim records.
- Checked the output field names and formats, page references and absence of the pack’s passport-number pattern.
- Visually inspected one extracted heading region per airline.
- Ran five focused tests covering clock formats, missing scheduled time, ambiguous fields, unfamiliar layouts and incomplete headings.

You can run the focused tests with:

```bash
python -m unittest discover -s Wayfarer_manifest_reader -p 'test_*.py' -v
```

The reserved final-test files have been left closed during this work. The reader uses geometry and labels learned from the development layouts. Its behaviour on future scans, moved headings and unfamiliar document layouts requires further evaluation. Recognising an airline alone cannot establish that a new layout is reliable. The strict field patterns and review-needed outcomes reduce how much content can reach the output, and the full application must keep those boundaries when it displays evidence or records errors.

The original PDFs remain the underlying evidence. The generated output is a structured extract for this experiment.
