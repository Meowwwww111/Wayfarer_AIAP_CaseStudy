"""Check reference lookups and arithmetic on two known development examples.

Hotel counts and Ops notes below are explicitly manual demo inputs. Their
automatic extraction and evidence validation belong to the later workflow.
"""

import argparse
import json
from pathlib import Path

from wayfarer_core.calculation import ClaimFacts, calculate_claim
from wayfarer_core.references import ReferenceStore


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("development/data-pack"))
    parser.add_argument("--flights", type=Path, default=Path("outputs/permitted_flight_details.json"))
    parser.add_argument("--output", type=Path, default=Path("outputs/shared_calculator_demo.json"))
    arguments = parser.parse_args()
    references = ReferenceStore(arguments.data)
    flights = {row["claim_id"]: row for row in json.loads(arguments.flights.read_text(encoding="utf-8"))}
    examples = [
        {"claim_id": "C-0901", "claimed_sgd": "350.00", "guest_count": 18,
         "guest_document": "C-0901/rooming list final.pdf", "ops_amendments": []},
        {"claim_id": "C-0917", "claimed_sgd": "1110.00", "guest_count": 29,
         "guest_document": "C-0917/Rooming list - Hotel Corso Lucente.pdf",
         "ops_amendments": [{"field": "status", "old_value": "Freelancer", "new_value": "Staff",
                             "source": {"document": "C-0917/Claim_LimMeiLing_EU-ITA-2609-B.pdf", "page": 1}}]},
    ]
    results = []
    print("Development demo: hotel counts and Ops notes are supplied manually.")
    for example in examples:
        claim_id = example["claim_id"]
        flight = flights.get(claim_id)
        if flight is None or flight.get("status") != "ready":
            raise ValueError("development_flight_record_not_ready")
        for document in [flight["source_document"], example["guest_document"]]:
            if not (arguments.data / "claims" / document).is_file():
                raise ValueError("development_source_document_missing")
        facts = ClaimFacts(
            claim_id=claim_id, tour_code=flight["tour_code"], claimed_sgd=example["claimed_sgd"],
            scheduled_departure=flight["scheduled_departure"],
            flight_source={"document": flight["source_document"], "page": 1},
            guest_count=example["guest_count"], guest_source={"document": example["guest_document"], "page": 1},
            supporting_documents_complete=True, ops_amendments=example["ops_amendments"],
        )
        result = calculate_claim(facts, references)
        result["input_mode"] = "development_demo_with_manual_guest_and_amendment_facts"
        results.append(result)
        print(f"{claim_id}: daily {result['daily_allowance_sgd']}, "
              f"flight extra {result['post_midnight_sgd']}, group extra {result['large_group_sgd']}, "
              f"total SGD {result['calculated_sgd']} ({result['status']})")

    incomplete = ClaimFacts.model_validate({**facts.model_dump(), "guest_count": None, "guest_source": None})
    pending = calculate_claim(incomplete, references)
    pending["input_mode"] = "development_missing_guest_count_check"
    results.append(pending)
    if pending["calculated_sgd"] is not None or pending["status"] != "needs_information":
        raise AssertionError("Missing hotel evidence must leave the final amount pending.")
    print("Missing guest count: final amount pending; supported daily allowance retained.")
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print("Saved shared calculator demo results.")


if __name__ == "__main__":
    main()
