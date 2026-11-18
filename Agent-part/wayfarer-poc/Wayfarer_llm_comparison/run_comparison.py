"""Run fresh fixed-workflow and/or single-agent reviews on development inputs."""

import argparse
import asyncio
from collections import Counter
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from manifest_reader import NeedsReview
from wayfarer_core.evidence import identify_failed_claim_tour, read_claim_folder, resolve_replacements
from wayfarer_core.references import ReferenceStore
from wayfarer_llm.config import SetupError, load_settings
from wayfarer_llm.model import ModelGateway, safe_payload
from wayfarer_llm.orchestration import PROMPT_VERSION, run_claim
from wayfarer_llm.tools import ToolSession


DEVELOPMENT_IDS = {"C-0901", "C-0905", "C-0906", "C-0907", "C-0908", "C-0909", "C-0911", "C-0912",
                   "C-0916", "C-0917", "C-0918", "C-0919", "C-0920", "C-0921", "C-0922", "C-0924",
                   "C-0927", "C-0928", "C-0929", "C-0930"}


def prepare(data_root):
    started = perf_counter()
    references = ReferenceStore(data_root)
    folders = sorted(p for p in (data_root / "claims").iterdir() if p.is_dir() and p.name.startswith("C-"))
    if not folders or not {p.name for p in folders}.issubset(DEVELOPMENT_IDS):
        raise SetupError("This development runner accepts development claim IDs only. Keep reserved inputs closed until the frozen final evaluation.")
    evidence, errors, preparation_times = {}, {}, {}
    for folder in folders:
        before = perf_counter()
        try:
            evidence[folder.name] = read_claim_folder(folder, references)
        except NeedsReview as error:
            errors[folder.name] = {"reason": str(error), "tour_code": identify_failed_claim_tour(folder)}
        except Exception:
            errors[folder.name] = {"reason": "document_registration_failed", "tour_code": identify_failed_claim_tour(folder)}
        preparation_times[folder.name] = perf_counter() - before
    links, problems = resolve_replacements(evidence)
    return references, evidence, errors, links, problems, preparation_times, perf_counter() - started


async def run(data_root, selected, approaches, repeats, settings, output_directory, gateway=None):
    references, evidence, errors, links, problems, preparation_times, preparation_seconds = prepare(data_root)
    existing = set(evidence) | set(errors)
    if not set(selected).issubset(existing):
        raise SetupError("A selected claim is absent from this development input folder.")
    batch_id = str(uuid4())
    output_directory.mkdir(parents=True, exist_ok=True)
    stream_path = output_directory / ("comparison_" + batch_id + ".jsonl")
    failed_tours = {row["tour_code"] for row in errors.values() if row["tour_code"]}
    unidentified = any(row["tour_code"] is None for row in errors.values())
    results = []
    started = perf_counter()
    owns_gateway = gateway is None
    gateway = gateway or ModelGateway(settings)
    try:
        with stream_path.open("x", encoding="utf-8") as stream:
            for repeat in range(1, repeats + 1):
                # Alternate order across repeats to reduce a consistent ordering
                # advantage. Each claim/approach gets new state and fresh calls.
                order = approaches if repeat % 2 else list(reversed(approaches))
                for claim_id in selected:
                    for approach in order:
                        if claim_id in errors:
                            row = {"claim_id": claim_id, "tour_code": errors[claim_id]["tour_code"],
                                   "approach": approach, "run_status": "error", "status": "needs_manual_review",
                                   "run_reason": errors[claim_id]["reason"], "calculated_sgd": None,
                                   "payment_approved": False, "model_calls": 0, "model_cost_usd": "0.00",
                                   "provenance_screen_pass": False, "complete_review_pass": None,
                                   "run_id": str(uuid4()), "elapsed_seconds": 0.0}
                        else:
                            session = ToolSession(evidence[claim_id], references, evidence, links, problems, failed_tours, unidentified)
                            row = await run_claim(approach, session, gateway, settings)
                        row.update(batch_id=batch_id, repeat=repeat,
                                   shared_reader_seconds=round(preparation_times[claim_id], 6))
                        safe_payload(row)
                        stream.write(json.dumps(row, ensure_ascii=False) + "\n")
                        stream.flush()
                        results.append(row)
                        amount = row.get("calculated_sgd")
                        label = "SGD " + amount if amount is not None else "amount pending"
                        print(f"{approach} repeat {repeat} {claim_id}: {label}; {row['run_status']}; {row['model_calls']} model call(s)", flush=True)
                        if row.get("run_reason") in {"deployment_authentication_failed", "deployment_request_configuration_failed"}:
                            raise SetupError("The deployment rejected authentication or request settings. Stopped the batch; completed attempts remain in " + str(stream_path))
    finally:
        if owns_gateway:
            await gateway.close()
    source_root = Path(__file__).parent
    code_files = sorted(source_root.glob("wayfarer_core/*.py")) + sorted(source_root.glob("wayfarer_llm/*.py")) + [Path(__file__), source_root / "manifest_reader.py"]
    report = {"schema_version": "wayfarer.model_comparison.v1", "batch_id": batch_id,
              "created_at_utc": datetime.now(timezone.utc).isoformat(), "dataset": "development",
              "prompt_version": PROMPT_VERSION, "settings": settings.public(),
              "endpoint_fingerprint": hashlib.sha256(settings.endpoint.encode()).hexdigest(),
              "selected_claims": selected, "approaches": approaches, "repeats": repeats,
              "shared_reader_seconds": round(preparation_seconds, 6),
              "model_processing_seconds": round(perf_counter() - started, 6),
              "reference_versions": references.versions,
              "code_versions": {str(p.relative_to(source_root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in code_files},
              "dependencies": {name: version(name) for name in ["openai", "pydantic", "openpyxl", "PyMuPDF", "python-dotenv"]},
              "run_status_counts": dict(Counter(r["run_status"] for r in results)),
              "notes": ["Fresh model requests and session state; read-only parsed evidence shared equally.",
                        "Candidate facts are independently checked against the same deterministic readers as the Python baseline.",
                        "Provenance screen is an automated consistency check; complete review requires independent human assessment.",
                        "Boarding-pass presence only; Finance inspects identity, dates and both journey legs.",
                        "Unknown or unpriced model cost is null, not zero."], "results": results}
    safe_payload(report)
    report_path = output_directory / ("comparison_" + batch_id + ".json")
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (output_directory / "comparison_latest.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("development/data-pack"))
    parser.add_argument("--claims", nargs="+", default=["C-0901"])
    parser.add_argument("--all-development", action="store_true")
    parser.add_argument("--approach", choices=["workflow", "agent", "both"], default="both")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"))
    args = parser.parse_args()
    if not 1 <= args.repeats <= 10:
        parser.error("Use 1–10 development repeats. The planned final evaluation is separate.")
    selected = sorted(DEVELOPMENT_IDS) if args.all_development else args.claims
    if len(selected) != len(set(selected)) or not set(selected).issubset(DEVELOPMENT_IDS):
        parser.error("Select distinct development claim IDs only.")
    try:
        settings = load_settings(args.env_file)
        output = asyncio.run(run(args.data, selected, ["workflow", "agent"] if args.approach == "both" else [args.approach],
                                 args.repeats, settings, args.output_dir))
    except SetupError as error:
        parser.exit(1, "Setup: " + str(error) + "\n")
    except Exception:
        parser.exit(1, "Run failed: check the input folder and dependencies. Saved per-claim records, if any, remain in outputs.\n")
    print("Saved comparison:", output)
    print("Finance approval and independent review assessment are still required.")


if __name__ == "__main__":
    main()
