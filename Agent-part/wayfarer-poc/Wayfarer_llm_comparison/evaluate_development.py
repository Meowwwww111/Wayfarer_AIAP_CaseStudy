"""Score saved development predictions; labels never enter a model request."""

import argparse
from collections import defaultdict
import csv
from decimal import Decimal
import io
import json
from pathlib import Path
from statistics import mean, median
from zipfile import ZipFile

from wayfarer_core.references import money


def percentile95(values):
    ordered = sorted(values)
    position = (len(ordered) - 1) * .95
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def evaluate(report, labels):
    if report.get("dataset") != "development":
        raise ValueError("development_report_required")
    keys = {row["claim_id"]: row for row in labels}
    if len(keys) != len(labels):
        raise ValueError("duplicate_label_id")
    selected = report["selected_claims"]
    if not selected or len(set(selected)) != len(selected) or not set(selected).issubset(keys):
        raise ValueError("unknown_or_duplicate_selected_claim")
    expected_groups = {(approach, repeat) for approach in report["approaches"] for repeat in range(1, report["repeats"] + 1)}
    groups = defaultdict(list)
    records = []
    for row in report["results"]:
        key = keys[row["claim_id"]]
        predicted = row.get("calculated_sgd")
        expected = money(key["correct_sgd"])
        delta = money(predicted) - expected if predicted is not None else None
        passed = row["run_status"] == "completed" and delta == Decimal("0")
        record = {"claim_id": row["claim_id"], "approach": row["approach"], "repeat": row["repeat"],
                  "amount_matches": passed, "expected_sgd": format(expected, ".2f"), "calculated_sgd": predicted,
                  "difference_from_key_sgd": format(delta, ".2f") if delta is not None else None,
                  "run_status": row["run_status"], "review_status": row["status"],
                  "provenance_screen_pass": bool(row.get("provenance_screen_pass")) and row["run_status"] == "completed",
                  "complete_review_pass": None}
        records.append(record)
        groups[(row["approach"], row["repeat"])].append((row, record))
    if set(groups) != expected_groups:
        raise ValueError("missing_or_extra_approach_repeat")
    summaries = []
    for (approach, repeat), pairs in sorted(groups.items()):
        if len(pairs) != len(selected) or {row["claim_id"] for row, _ in pairs} != set(selected):
            raise ValueError("claim_ids_must_match_in_every_repeat")
        times = [row["elapsed_seconds"] for row, _ in pairs]
        costs = [row.get("model_cost_usd") for row, _ in pairs]
        summaries.append({
            "approach": approach, "repeat": repeat, "claims": len(pairs),
            "amount_matches": sum(record["amount_matches"] for _, record in pairs),
            "provenance_screen_passes": sum(record["provenance_screen_pass"] for _, record in pairs),
            "complete_review_passes": None,
            "processing_failures": sum(row["run_status"] != "completed" for row, _ in pairs),
            "overpayments": sum(record["difference_from_key_sgd"] is not None and Decimal(record["difference_from_key_sgd"]) > 0 for _, record in pairs),
            "underpayments": sum(record["difference_from_key_sgd"] is not None and Decimal(record["difference_from_key_sgd"]) < 0 for _, record in pairs),
            "pending_amounts": sum(row.get("calculated_sgd") is None for row, _ in pairs),
            "median_seconds": median(times), "p95_seconds": percentile95(times),
            "mean_model_calls": mean(row["model_calls"] for row, _ in pairs),
            "known_prompt_tokens": sum(row.get("prompt_tokens", 0) for row, _ in pairs),
            "known_completion_tokens": sum(row.get("completion_tokens", 0) for row, _ in pairs),
            "unknown_usage_calls": sum(row.get("unknown_usage_calls", 0) for row, _ in pairs),
            "total_model_cost_usd": str(sum((Decimal(v) for v in costs), Decimal("0"))) if all(v is not None for v in costs) else None,
        })
    return {"dataset": "development", "source_batch_id": report["batch_id"], "distinct_claims": len(selected),
            "claim_processing_runs": len(records), "summaries": summaries, "results": records,
            "notes": ["Failed and pending runs stay in the amount-score denominator.",
                      "Provenance is a reader-consistency screen, not independent document verification.",
                      "Complete-review scores remain unknown until the human evidence/flag/action checklist is assessed."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=Path("outputs/comparison_latest.json"))
    parser.add_argument("--scoring-zip", type=Path, required=True)
    args = parser.parse_args()
    try:
        with ZipFile(args.scoring_zip) as archive:
            labels = list(csv.DictReader(io.StringIO(archive.read("development/checked_claims.csv").decode("utf-8-sig"))))
        result = evaluate(json.loads(args.results.read_text(encoding="utf-8")), labels)
    except Exception:
        parser.exit(1, "Evaluation failed: check the saved development report, selected claims and separate scoring ZIP.\n")
    output = args.results.with_name(args.results.stem + "_scores.json")
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    checklist = args.results.with_name(args.results.stem + "_human_review.csv")
    # Preserve any human work when a report is scored again.
    if not checklist.exists():
        with checklist.open("x", newline="", encoding="utf-8") as stream:
            columns = ["claim_id", "approach", "repeat", "sources_correct", "all_required_flags_present",
                       "missing_or_conflicting_evidence_handled", "next_action_useful", "complete_review_pass", "notes"]
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader()
            for row in result["results"]:
                writer.writerow({key: row[key] for key in ["claim_id", "approach", "repeat"]})
    for row in result["summaries"]:
        print(f"{row['approach']} repeat {row['repeat']}: {row['amount_matches']}/{row['claims']} amounts; "
              f"{row['processing_failures']} incomplete/failed; mean {row['mean_model_calls']:.1f} model calls")
    print("Saved scores and a blank human-review checklist. Complete-review quality is not automatically established.")


if __name__ == "__main__":
    main()
