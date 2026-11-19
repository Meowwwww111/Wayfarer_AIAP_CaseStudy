"""Calculate a local rules baseline; prepare reviews, never approve payment."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from manifest_reader import NeedsReview
from wayfarer_core.calculation import calculate_claim
from wayfarer_core.evidence import identify_failed_claim_tour, read_claim_folder, resolve_replacements
from wayfarer_core.references import ReferenceStore


def run_batch(data_root):
    start = perf_counter()
    references = ReferenceStore(data_root)  # Global setup errors stop the run.
    folders = sorted(p for p in (data_root / "claims").iterdir()
                     if p.is_dir() and p.name.startswith("C-"))
    if not folders:
        raise ValueError("no_claim_folders_found")
    run_id = str(uuid4())
    evidence, errors, timings = {}, {}, {}
    for folder in folders:
        before = perf_counter()
        try:
            evidence[folder.name] = read_claim_folder(folder, references)
        except NeedsReview as error:
            errors[folder.name] = {"status": "needs_manual_review", "reason": str(error)}
        except Exception:
            # Exception strings can contain paths or document text; never log them.
            errors[folder.name] = {"status": "needs_manual_review", "run_status": "error",
                                   "reason": "document_or_reference_read_failed"}
        if folder.name in errors:
            errors[folder.name]["tour_code"] = identify_failed_claim_tour(folder)
        timings[folder.name] = perf_counter() - before
    links, problems = resolve_replacements(evidence)
    # If another claim failed parsing, a known same-tour claim must not pass a
    # duplicate check solely because the failed claim was invisible. Conservatively
    # require batch inspection until every submitted claim can be identified.
    unidentified = {cid for cid, error in errors.items() if error["tour_code"] is None}
    failed_tours = {error["tour_code"] for error in errors.values() if error["tour_code"]}
    results = []
    for folder in folders:
        claim_id = folder.name
        before = perf_counter()
        row = {"claim_id": claim_id, "payment_approved": False,
               "run_status": "completed", "model_calls": 0, "model_cost_usd": "0.00"}
        if claim_id in errors:
            row.update(errors[claim_id])
        else:
            item = evidence[claim_id]
            try:
                facts = item.validate(item.facts())
                row.update(calculate_claim(facts, references))
                if claim_id in problems or unidentified or item.tour_code in failed_tours:
                    row.update(status="needs_manual_review", calculated_sgd=None,
                               reason=problems.get(claim_id, "same_tour_claim_needs_review" if item.tour_code in failed_tours
                                                   else "batch_contains_unidentified_claim"))
                elif claim_id in links:
                    newer, source = links[claim_id]
                    # Preserve the earlier calculation for explanation but make
                    # the amount due zero only after deterministic link validation.
                    row["pre_replacement_calculation_sgd"] = row.get("calculated_sgd")
                    facts = facts.model_copy(update={"replaced_by": newer, "replacement_source": source})
                    row.update(calculate_claim(facts, references))
                row["evidence"] = item.public_summary()
            except NeedsReview as error:
                row.update(status="needs_manual_review", calculated_sgd=None, reason=str(error))
            except Exception:
                row.update(status="needs_manual_review", run_status="error", calculated_sgd=None,
                           reason="calculation_or_validation_failed")
        row["elapsed_seconds"] = round(timings[claim_id] + perf_counter() - before, 6)
        results.append(row)
    source_root = Path(__file__).parent
    code_files = sorted(source_root.glob("wayfarer_core/*.py")) + [source_root / "manifest_reader.py", Path(__file__)]
    return {
        "schema_version": "wayfarer.rules_baseline.v1",
        "run_id": run_id, "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "approach": "plain_python_rules_baseline",
        "input_mode": "automatic_local_pdf_readers",
        "dataset_label": "provided_input_folder", "claim_count": len(results),
        "status_counts": dict(Counter(r["status"] for r in results)),
        "model_calls": 0, "model_cost_usd": "0.00", "elapsed_seconds": round(perf_counter() - start, 6),
        "reference_versions": references.versions,
        "code_versions": {str(p.relative_to(source_root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in code_files},
        "dependencies": {name: version(name) for name in ["pydantic", "openpyxl", "PyMuPDF"]},
        "limitations": ["Development-template readers; unfamiliar layouts require review.",
                        "Boarding-pass presence is checked; identity, dates and both journey legs require officer inspection.",
                        "These records are prepared reviews; Finance must authorise any payment."],
        "results": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("development/data-pack"))
    parser.add_argument("--output", type=Path, default=Path("outputs/baseline_results.json"))
    args = parser.parse_args()
    if not (args.data / "claims").is_dir():
        parser.error("Claims folder missing. Run from wayfarer-poc, or pass --data PATH/data-pack.")
    try:
        report = run_batch(args.data)
    except Exception:
        parser.exit(1, "Setup failed: check the five reference files and their supplied formats.\n")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # A new run gets a separate archive; the requested path points to the latest run.
    archive = args.output.with_name(args.output.stem + "_" + report["run_id"] + args.output.suffix)
    serialised = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    archive.write_text(serialised, encoding="utf-8")
    args.output.write_text(serialised, encoding="utf-8")
    print("Plain-Python baseline: claims, hotel counts and Ops notes read from PDFs. No model calls.")
    for row in report["results"]:
        amount = row.get("calculated_sgd")
        label = f"SGD {amount}" if amount is not None else "amount pending"
        print(f"{row['claim_id']}: {label} ({row['status']})")
    print(f"Saved {report['claim_count']} reviews to {args.output}. Finance approval is still required.")


if __name__ == "__main__":
    main()
