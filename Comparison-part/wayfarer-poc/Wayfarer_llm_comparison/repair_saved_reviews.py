"""Fix replaced-claim presentation in a NEW saved report, without model calls."""

import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from wayfarer_core.calculation import calculate_claim
from wayfarer_core.evidence import read_claim_folder, resolve_replacements
from wayfarer_core.references import ReferenceStore


def repair(report, data_root, source_sha256):
    references = ReferenceStore(data_root)
    if report.get("dataset") != "development" or report["reference_versions"] != references.versions:
        raise ValueError("references_changed_or_report_not_development")
    checked = set()
    claims_root = (data_root / "claims").resolve()
    for row in report["results"]:
        for document in row.get("evidence", {}).get("documents", []):
            path = (claims_root / document["document"]).resolve()
            if not path.is_relative_to(claims_root):
                raise ValueError("document_outside_claims_scope")
            if path not in checked:
                if hashlib.sha256(path.read_bytes()).hexdigest() != document["sha256"]:
                    raise ValueError("source_document_changed")
                checked.add(path)
    items = {claim_id: read_claim_folder(claims_root / claim_id, references)
             for claim_id in report["selected_claims"]}
    links, problems = resolve_replacements(items)
    output = copy.deepcopy(report)
    changed = []
    for row in output["results"]:
        if row.get("status") != "replaced":
            continue
        claim_id = row["claim_id"]
        if claim_id in problems or claim_id not in links:
            raise ValueError("replacement_link_requires_review")
        newer, source = links[claim_id]
        facts = items[claim_id].facts().model_copy(update={"replaced_by": newer, "replacement_source": source})
        result = calculate_claim(facts, references)
        if row.get("calculated_sgd") != result["calculated_sgd"] or row.get("replaced_by") != newer:
            raise ValueError("repair_would_change_payment_decision")
        row.update(result)
        changed.append({"claim_id": claim_id, "approach": row["approach"], "repeat": row["repeat"]})
    output["presentation_fix"] = {
        "kind": "deterministic_replaced_claim_reporting_fix_v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_report_sha256": source_sha256, "source_batch_id": report["batch_id"],
        "model_reexecuted": False, "additional_model_calls": 0, "changed_rows": changed,
        "calculation_code_sha256": hashlib.sha256((Path(__file__).parent / "wayfarer_core/calculation.py").read_bytes()).hexdigest(),
        "note": "Original experiment settings, code versions, timings and model usage are preserved. Only replacement presentation was recomputed from unchanged sources; payable amounts are unchanged."}
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=Path("outputs/comparison_latest.json"))
    parser.add_argument("--data", type=Path, default=Path("development/data-pack"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    target = args.output or args.results.with_name(args.results.stem + "_review_fixed.json")
    if target.resolve() == args.results.resolve() or target.exists():
        parser.error("Choose a NEW output path with --output; the source and existing reports are preserved.")
    try:
        source = args.results.read_bytes()
        result = repair(json.loads(source), args.data, hashlib.sha256(source).hexdigest())
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    except Exception:
        parser.exit(1, "Review repair stopped: check the report and unchanged development sources. No model requests were made.\n")
    print(f"Fixed {len(result['presentation_fix']['changed_rows'])} replaced-claim review row(s).")
    print("Payable amounts, original model usage and timings are unchanged. Additional model calls: 0.")
    print("Saved NEW report:", target)


if __name__ == "__main__":
    main()
