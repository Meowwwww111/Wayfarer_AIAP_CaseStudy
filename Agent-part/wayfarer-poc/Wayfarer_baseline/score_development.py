"""Score development reviews separately from the application; never open holdout labels."""

import argparse
import csv
import io
import json
from pathlib import Path
from zipfile import ZipFile

from wayfarer_core.references import money


def score(report, labels):
    key = {}
    for label in labels:
        claim_id = label["claim_id"]
        if claim_id in key:
            raise ValueError("duplicate_label_id")
        key[claim_id] = label
    predictions = {row["claim_id"]: row for row in report["results"]}
    if len(predictions) != len(report["results"]) or set(predictions) != set(key):
        raise ValueError("prediction_ids_must_equal_development_label_ids")
    rows = []
    for claim_id, label in sorted(key.items()):
        prediction = predictions[claim_id]
        amount = prediction.get("calculated_sgd")
        claimed = prediction.get("claimed_sgd")
        rows.append({
            "claim_id": claim_id, "tour_code_matches": prediction.get("tour_code") == label["tour_code"],
            "amount_matches": amount is not None and money(amount) == money(label["correct_sgd"]),
            "claimed_amount_matches": claimed is not None and money(claimed) == money(label["claimed_sgd"]),
            "expected_sgd": format(money(label["correct_sgd"]), ".2f"), "calculated_sgd": amount,
            "review_status": prediction["status"],
        })
    return {
        "dataset": "development", "source_run_id": report["run_id"], "claim_count": len(rows),
        "amount_matches": sum(row["amount_matches"] for row in rows),
        "claimed_amount_matches": sum(row["claimed_amount_matches"] for row in rows),
        "tour_code_matches": sum(row["tour_code_matches"] for row in rows),
        "note": "Amount/key checks do not establish evidence completeness, boarding-pass validity or payment approval.",
        "results": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=Path("outputs/baseline_results.json"))
    parser.add_argument("--scoring-zip", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("outputs/development_score.json"))
    args = parser.parse_args()
    try:
        with ZipFile(args.scoring_zip) as archive:
            # Fixed member: no option to read the final-test key during development.
            labels = list(csv.DictReader(io.StringIO(archive.read("development/checked_claims.csv").decode("utf-8-sig"))))
        result = score(json.loads(args.results.read_text(encoding="utf-8")), labels)
    except Exception:
        parser.exit(1, "Scoring failed: check results, development IDs and the separate scoring ZIP.\n")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Development amount matches: {result['amount_matches']}/{result['claim_count']}")
    print(f"Claimed-amount matches: {result['claimed_amount_matches']}/{result['claim_count']}")
    print("This measures development amounts, not final-test performance or full document verification.")


if __name__ == "__main__":
    main()
