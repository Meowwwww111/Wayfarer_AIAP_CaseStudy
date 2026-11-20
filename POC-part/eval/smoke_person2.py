"""Read-only consumer smoke of Person 1 APIs; actual Person 2 integration pending."""
from __future__ import annotations

from copy import deepcopy
import json

from eval.run import load_cases
from poc.wayfarer_ai.contracts import SyntheticBundle
from poc.wayfarer_ai.evidence import EvidenceBroker
from poc.wayfarer_ai.errors import BoundaryError
from poc.wayfarer_ai.pipeline import process_bundle, validate_candidate


def run_smoke():
    bundle = next(case["bundle"] for case in load_cases() if case["caseId"] == "normal")
    admitted = SyntheticBundle.model_validate(bundle)
    broker = EvidenceBroker(admitted)
    response = process_bundle(bundle)
    validated = validate_candidate(response, admitted.request, broker)
    matching_identity = all(response[key] == bundle["request"][key] for key in ("schemaVersion", "contractVersion", "operationId", "correlationId", "claimId", "claimVersion", "promptVersion", "configurationVersion"))
    stale = deepcopy(response)
    stale["facts"][0]["citations"][0]["version"] = "v-stale"
    try:
        validate_candidate(stale, admitted.request, broker)
        stale_rejected = False
    except BoundaryError as error:
        stale_rejected = error.code == "STALE_VERSION"
    authority = deepcopy(response)
    authority["approved"] = True
    try:
        validate_candidate(authority, admitted.request, broker)
        approval_rejected = False
    except BoundaryError as error:
        approval_rejected = error.code == "INVALID_SCHEMA"
    checks = {
        "matchingRequestIdentity": matching_identity,
        "strictCandidateSchema": validated.outcome == "ExtractedUnverified",
        "citationsResolve": all(broker.resolve(admitted.request, citation).readable for fact in validated.facts for citation in fact.citations),
        "staleCitationRejected": stale_rejected,
        "approvalFieldRejected": approval_rejected,
    }
    return {
        "mode": "fixture", "checkKind": "Person 1 read-only consumer contract simulation",
        "actualPerson2Integration": "not run", "contractVersion": validated.contractVersion,
        "schemaVersion": validated.schemaVersion, "checks": checks,
        "passed": all(checks.values()),
        "nextIntegrationStep": "Person 2 reviews this projection, issues authoritative broker scope and independently validates candidates before business calculation/review. This check creates no financial state.",
    }


def main():
    result = run_smoke()
    print(json.dumps(result, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
