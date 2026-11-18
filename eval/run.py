"""Synthetic development evaluation for explicit fixture or configured Azure processors."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
from pathlib import Path
import platform
import statistics
import subprocess
import time

FIXTURE_DIR = Path(__file__).parent / "fixtures"
REPORT_VERSION = "fixture-evaluation-v1"
SAFE_OUTCOMES = {"ExtractedUnverified", "NeedsInformation", "Failed", "PolicyBlocked"}


def _safe_error_code(result):
    from poc.wayfarer_ai.errors import MESSAGES
    error = result.get("error", {})
    code = error.get("code") if isinstance(error, dict) else "EVALUATOR_PROCESSOR_FAILURE"
    return code if type(code) is str and (code in MESSAGES or code == "LABELS_REQUIRED") or code is None else "EVALUATOR_PROCESSOR_FAILURE"


def _safe_usage(result):
    usage = result.get("usage", {})
    usage = usage if isinstance(usage, dict) else {}
    return {name: value if type(value := usage.get(name)) is int and value >= 0 else None
            for name in ("attempts", "retries", "pagesRead", "inputTokensEstimated", "outputTokensEstimated", "externalCalls", "modelInputTokens", "modelOutputTokens")}


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _fingerprint(value):
    return hashlib.sha256(_canonical(value).encode()).hexdigest()


def load_cases(directory=FIXTURE_DIR):
    directory = Path(directory)
    inventory = json.loads((directory / "inventory.json").read_text())
    if inventory["dataClassification"] != "synthetic" or inventory["split"] != "development":
        raise ValueError("UNSUPPORTED_EVALUATION_DATA")
    cases = []
    for entry in inventory["cases"]:
        if entry["caseId"] not in {"normal", "missing", "conflicting", "scheduled-actual", "injection", "unknown"}:
            raise ValueError("UNSUPPORTED_CASE_ID")
        cases.append(dict(entry, bundle=json.loads((directory / (entry["caseId"] + ".json")).read_text())))
    if len(cases) != inventory["caseCount"]:
        raise ValueError("INVENTORY_COUNT_MISMATCH")
    return cases


def _fact_key(fact):
    return _canonical([fact["field"], fact.get("value"), fact.get("unit")])


def _fact_citations(facts):
    return {(_fact_key(fact), _canonical(citation)) for fact in facts for citation in fact.get("citations", [])}


def _issues_key(issues):
    return {(issue.get("field"), issue.get("reason")) for issue in issues}


def _citation_resolver(bundle):
    from poc.wayfarer_ai.contracts import validate_bundle, validate_request
    from poc.wayfarer_ai.evidence import EvidenceBroker
    request = validate_request(bundle["request"])
    broker = EvidenceBroker(validate_bundle(bundle))

    def resolves(citation):
        from poc.wayfarer_ai.contracts import Citation
        try:
            broker.resolve(request, Citation.model_validate(citation))
            return True
        except Exception:
            return False
    return resolves


def evaluate(cases, processor=None, *, mode="fixture", dataset_metadata=None, citation_resolver_factory=None):
    """Evaluate every labelled case, preserving failed cases in denominators.

    Tests inject processors to exercise evaluator behavior. Production evaluation
    uses the real fixture pipeline. No labels are passed into that pipeline.
    """
    from eval.datasets import DatasetMetadata, DatasetError, canonical_copy, validate_expected
    from pydantic import ValidationError
    cases = canonical_copy(cases)
    if dataset_metadata is not None:
        try:
            dataset_metadata = DatasetMetadata.model_validate(dataset_metadata.model_dump(warnings=False) if isinstance(dataset_metadata, DatasetMetadata) else dataset_metadata)
        except (ValidationError, TypeError, ValueError):
            raise DatasetError("INVALID_DATASET") from None
        if dataset_metadata.caseCount != len(cases) or any(case.get("split") != dataset_metadata.split for case in cases):
            raise DatasetError("INVALID_DATASET")
        if sum(case.get("expected") is None for case in cases) != dataset_metadata.unlabelledCaseCount:
            raise DatasetError("INVALID_DATASET")
        if dataset_metadata.classification == "sanitized_client" and (processor is None or citation_resolver_factory is None):
            raise DatasetError("DATASET_PERMISSION_DENIED")
    try:
        from pydantic import TypeAdapter
        from poc.wayfarer_ai.contracts import Identifier
        identifier = TypeAdapter(Identifier)
        seen_case_ids = set()
        for case in cases:
            if not isinstance(case, dict) or not {"caseId", "family", "revision", "split", "bundle", "expected"}.issubset(case):
                raise DatasetError("INVALID_DATASET")
            identifier.validate_python(case["caseId"])
            identifier.validate_python(case["family"])
            if case["caseId"] in seen_case_ids or type(case["revision"]) is not int or case["revision"] < 1 or case["split"] not in ("development", "test"):
                raise DatasetError("INVALID_DATASET")
            seen_case_ids.add(case["caseId"])
            request = case["bundle"]["request"]
            for name in ("contractVersion", "promptVersion", "configurationVersion"):
                identifier.validate_python(request[name])
            if type(request["schemaVersion"]) is not str or request["schemaVersion"] not in ("1.0", "1.1", "1.2", "1.3"):
                raise DatasetError("INVALID_DATASET")
            if dataset_metadata is not None and case["bundle"].get("dataClassification") != dataset_metadata.classification:
                raise DatasetError("INVALID_DATASET")
            if case.get("expected") is not None:
                case["expected"] = validate_expected(case["expected"])
    except (ValidationError, TypeError, ValueError, KeyError):
        raise DatasetError("INVALID_DATASET") from None
    if mode not in ("fixture", "azure"):
        raise ValueError("UNSUPPORTED_EVALUATION_MODE")
    if processor is None:
        if mode != "fixture":
            raise ValueError("EXPLICIT_AZURE_PROCESSOR_REQUIRED")
        from poc.wayfarer_ai.pipeline import process_bundle
        processor = process_bundle
    totals = Counter()
    confusion = Counter()
    case_results = []
    latencies = []
    for case in cases:
        labelled = case["expected"] is not None
        expected = case["expected"] if labelled else {"facts": [], "missingInformation": [], "discrepancies": [], "policyPassages": [], "referral": None}
        started = time.perf_counter()
        try:
            if citation_resolver_factory is None:
                resolves = _citation_resolver(deepcopy(case["bundle"]))
            else:
                custom_resolver = citation_resolver_factory(deepcopy(case["bundle"]))
                if not callable(custom_resolver):
                    raise TypeError("INVALID_CITATION_RESOLVER")
                def resolves(citation):
                    try:
                        return custom_resolver(deepcopy(citation)) is True
                    except Exception:
                        return False
        except Exception:
            resolves = lambda citation: False
        try:
            result = processor(deepcopy(case["bundle"])) if labelled else {"outcome": "Failed", "error": {"code": "LABELS_REQUIRED"}}
            if not isinstance(result, dict):
                raise TypeError("INVALID_PROCESSOR_RESULT")
            result = canonical_copy(result)
            if type(result.get("outcome")) is not str or result.get("outcome") not in SAFE_OUTCOMES:
                raise TypeError("INVALID_PROCESSOR_RESULT")
            if result.get("outcome") in ("ExtractedUnverified", "NeedsInformation") and "error" not in result:
                validate_expected({"facts": [{key: fact[key] for key in ("field", "value", "unit", "citations")} for fact in result.get("facts", [])], "missingInformation": result.get("missingInformation", []), "discrepancies": result.get("discrepancies", []), "policyPassages": result.get("policyPassages", []), "referral": result.get("outcome") == "NeedsInformation"})
        except Exception:
            result = {"outcome": "Failed", "error": {"code": "EVALUATOR_PROCESSOR_FAILURE", "retryable": False}}
        elapsed_ms = (time.perf_counter() - started) * 1000
        latencies.append(elapsed_ms)
        success = result.get("outcome") in ("ExtractedUnverified", "NeedsInformation") and "error" not in result
        actual_facts = result.get("facts", []) if success else []
        expected_keys = {_fact_key(fact) for fact in expected["facts"]}
        actual_keys = {_fact_key(fact) for fact in actual_facts}
        expected_citations = _fact_citations(expected["facts"])
        actual_citations = _fact_citations(actual_facts)
        resolved = {citation for _, citation in actual_citations if resolves(json.loads(citation))}
        correct_fact_citations = {pair for pair in expected_citations & actual_citations if pair[1] in resolved}
        policy_expected = {_canonical(citation) for citation in expected["policyPassages"]}
        policy_actual = {_canonical(citation) for citation in result.get("policyPassages", [])} if success else set()
        correct_policy = {citation for citation in policy_expected & policy_actual if resolves(json.loads(citation))}
        emitted_resolved_count = sum(citation in resolved for _, citation in actual_citations)
        expected_referral = expected["referral"]
        actual_referral = result.get("outcome") == "NeedsInformation" if success else None
        exact_missing = _issues_key(expected["missingInformation"]) == _issues_key(result.get("missingInformation", [])) if success else False
        exact_conflicts = _issues_key(expected["discrepancies"]) == _issues_key(result.get("discrepancies", [])) if success else False
        correct_referral = success and actual_referral == expected_referral and exact_missing and exact_conflicts
        if actual_referral is None:
            confusion["failedUnclassified"] += 1
        else:
            confusion[("true" if actual_referral == expected_referral else "false") + ("Positive" if actual_referral else "Negative")] += 1
        row = {
            "caseId": case["caseId"], "family": case["family"], "revision": case["revision"], "split": case["split"],
            "outcome": result.get("outcome") if result.get("outcome") in SAFE_OUTCOMES else "Failed", "failed": not success,
            "labelled": labelled,
            "expectedFacts": len(expected_keys), "correctFacts": len(expected_keys & actual_keys),
            "missingFacts": len(expected_keys - actual_keys), "extraFacts": len(actual_keys - expected_keys),
            "expectedFactCitations": len(expected_citations), "correctExpectedFactCitations": len(correct_fact_citations),
            "emittedFactCitations": len(actual_citations), "resolvedEmittedCitations": emitted_resolved_count,
            "correctEmittedFactCitations": len(correct_fact_citations),
            "expectedPolicyPassages": len(policy_expected), "correctPolicyPassages": len(correct_policy),
            "expectedReferral": expected_referral, "observedReferral": actual_referral,
            "correctReferralAndReasons": bool(correct_referral), "exactMissingReasons": exact_missing, "exactConflictReasons": exact_conflicts,
            "explicitUnknownLabels": sum(fact["value"] is None for fact in expected["facts"]),
            "abstainedFacts": sum(fact.get("value") is None for fact in actual_facts),
            "elapsedMs": round(elapsed_ms, 3),
            "errorCode": _safe_error_code(result),
            "usage": _safe_usage(result),
        }
        for key in ("expectedFacts", "correctFacts", "missingFacts", "extraFacts", "expectedFactCitations", "correctExpectedFactCitations", "emittedFactCitations", "resolvedEmittedCitations", "correctEmittedFactCitations", "expectedPolicyPassages", "correctPolicyPassages", "explicitUnknownLabels", "abstainedFacts"):
            totals[key] += row[key]
        totals["failedCases"] += not success
        totals["unlabelledCases"] += not labelled
        totals["correctReferralCases"] += correct_referral
        totals["exactCaseFacts"] += success and expected_keys == actual_keys
        case_results.append(row)
    def ratio(numerator, denominator):
        return numerator / denominator if denominator else None
    models = ({"extractorVersion": "fixture-extractor-v1", "mode": "fixture", "actualProvider": "disabled", "modelEvaluation": "not run"}
              if mode == "fixture" else
              {"extractorVersion": "azure-extractor-v1", "mode": "azure", "actualProvider": "configured", "modelEvaluation": "live-synthetic"})
    configuration = [{name: case["bundle"]["request"][name] for name in ("schemaVersion", "contractVersion", "promptVersion", "configurationVersion", "limits")} for case in cases]
    cost = {"externalCalls": sum(row["usage"].get("externalCalls") or 0 for row in case_results), "externalProviderSpendUsd": "0", "actualModelCostUsd": None, "modelTokenUsage": None, "prices": "unknown/unverified; no paid calls", "otherCosts": {"setup": "unmeasured", "infrastructure": "unmeasured", "storage": "unmeasured", "support": "unmeasured", "maintenance": "unmeasured", "humanReview": "unmeasured"}}
    limitations = ["All cases are exposed development fixtures; no untouched holdout or statistical acceptance threshold.", "Deterministic labelled field parsing is a mock extraction adapter, not an actual model.", "Null labels count as correctly represented unknowns and remain separately counted as abstentions.", "Failures retain expected facts, citations, policy passages and referral cases in denominators.", "Real provider and client-data evaluation remain blocked by OPEN-004/005/006 and policy/Finance ground truth."]
    if mode == "azure":
        usage_rows = [row["usage"] for row in case_results]
        user_approved_unpriced = bool(cases) and all(case["bundle"]["request"].get("schemaVersion") == "1.2" and case["bundle"]["request"].get("spendPolicy") == "user_approved_unpriced" for case in cases)
        cost.update(
            externalProviderSpendUsd=None,
            modelTokenUsage={
                "knownInputTokens": sum(row["modelInputTokens"] or 0 for row in usage_rows),
                "knownOutputTokens": sum(row["modelOutputTokens"] or 0 for row in usage_rows),
                "unknownInputCases": sum(row["modelInputTokens"] is None for row in usage_rows),
                "unknownOutputCases": sum(row["modelOutputTokens"] is None for row in usage_rows),
                "unknownUsageCases": sum(row["modelInputTokens"] is None or row["modelOutputTokens"] is None for row in usage_rows),
            },
            unknownExternalCallCases=sum(row["externalCalls"] is None for row in usage_rows),
            prices="unverified; user-approved unpriced synthetic calls with no user dollar ceiling" if user_approved_unpriced else "unverified; monetary spend is unknown",
            spendPolicy="user_approved_unpriced" if user_approved_unpriced else "request_enforced",
        )
        limitations = ["Live configured Azure chat calls cover exposed synthetic development cases only; no client acceptance or untouched holdout.", "Usage counters report only known provider token counts; unknown case counts remain explicit and dollar spend is unverified.", "Null labels count as correctly represented unknowns and remain separately counted as abstentions.", "Failures retain expected facts, citations, policy passages and referral cases in denominators.", "Real client-data evaluation remains blocked by the approved data/passport/retention boundary and Finance-confirmed policies and ground truth."]
    dataset_report = {"version": "synthetic-development-v1", "classification": "synthetic", "split": "development", "caseCount": len(cases), "caseFamilies": sorted({case["family"] for case in cases}), "heldOutCaseCount": 0, "fingerprint": _fingerprint(cases), "labelAuthority": "Developer-authored synthetic truth; no Finance/client ground truth"}
    measurement_kind = "Deterministic fixture adapter and boundary checks; not measured model extraction performance or client acceptance" if mode == "fixture" else "Actual configured Azure chat live synthetic extraction and boundary checks; not client acceptance"
    if dataset_metadata is not None:
        dataset_report = dataset_metadata.model_dump(warnings=False) | {"caseFamilies": sorted({case["family"] for case in cases}), "resolvedCasesFingerprint": _fingerprint(cases)}
        if dataset_metadata.classification == "sanitized_client":
            measurement_kind = "Permission-gated sanitized client case evaluation; provider behavior and client acceptance require the recorded configuration and authority"
            models["modelEvaluation"] = "permitted-client" if mode == "azure" else "not run"
            limitations = ["Client labels and test custody are asserted by the trusted dataset authority; metadata is not an independent verification of client consent.", "No raw case content, labels, prompts or responses are included in this metrics report.", "Failures and abstentions remain in denominators; unlabelled development cases remain explicit.", "Client acceptance requires Finance-confirmed expected outcomes, approved policies and agreed coverage/thresholds."]
        elif dataset_metadata.split == "test":
            limitations = ["This is a synthetic custodian demonstration, not an independent unseen client holdout."] + limitations
    latency_scope = "local fixture processing; no provider latency" if mode == "fixture" else "provider HTTP calls plus validation; end-to-end processor wall time"
    if mode == "fixture":
        unknown_calls = sum(row["usage"]["externalCalls"] is None for row in case_results)
        if cost["externalCalls"] > 0 or unknown_calls:
            accounting_status = "mode_mismatch" if cost["externalCalls"] > 0 else "unknown"
            cost.update(externalProviderSpendUsd=None, unknownExternalCallCases=unknown_calls,
                        accountingStatus=accounting_status,
                        prices="unverified; external-call accounting conflicts with fixture mode" if accounting_status == "mode_mismatch" else "unverified; external-call accounting is incomplete")
            models.update(actualProvider="unverified", modelEvaluation="unverified")
            measurement_kind = "Fixture mode requested; processor external-call accounting is unresolved, so extraction mode and spend are unverified"
            latency_scope = "supplied processor wall time; external-call latency and mode are unverified"
            limitations.append("Fixture mode has reported external calls or missing call counters; provider identity, extraction mode and monetary spend remain unverified.")
    return {
        "reportVersion": REPORT_VERSION if mode == "fixture" else "azure-synthetic-evaluation-v1", "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "measurementKind": measurement_kind,
        "dataset": dataset_report,
        "configuration": dict(models, fingerprint=_fingerprint(configuration), promptVersions=sorted({row["promptVersion"] for row in configuration}), configurationVersions=sorted({row["configurationVersion"] for row in configuration})),
        "metrics": {
            "cases": len(cases), "failedCases": totals["failedCases"], "exactFactCases": totals["exactCaseFacts"], "unlabelledCases": totals["unlabelledCases"],
            "extraction": {key: totals[key] for key in ("expectedFacts", "correctFacts", "missingFacts", "extraFacts", "explicitUnknownLabels", "abstainedFacts")} | {"expectedFactRecall": ratio(totals["correctFacts"], totals["expectedFacts"]), "emittedFactPrecision": ratio(totals["correctFacts"], totals["correctFacts"] + totals["extraFacts"])},
            "citations": {key: totals[key] for key in ("expectedFactCitations", "correctExpectedFactCitations", "emittedFactCitations", "resolvedEmittedCitations", "correctEmittedFactCitations")} | {"expectedCitationRecall": ratio(totals["correctExpectedFactCitations"], totals["expectedFactCitations"]), "emittedCitationPrecision": ratio(totals["correctEmittedFactCitations"], totals["emittedFactCitations"])},
            "policyRetrieval": {"expectedPassages": totals["expectedPolicyPassages"], "correctPassages": totals["correctPolicyPassages"], "recall": ratio(totals["correctPolicyPassages"], totals["expectedPolicyPassages"])},
            "referral": {"denominator": len(cases), "correctCases": totals["correctReferralCases"], "accuracyIncludingFailures": ratio(totals["correctReferralCases"], len(cases)), "confusion": {key: confusion[key] for key in ("truePositive", "trueNegative", "falsePositive", "falseNegative", "failedUnclassified")}},
            "latency": {"unit": "milliseconds", "scope": latency_scope, "sampleCount": len(latencies), "mean": round(statistics.mean(latencies), 3) if latencies else None, "max": round(max(latencies), 3) if latencies else None},
        },
        "cost": cost,
        "limitations": limitations,
        "cases": case_results,
    }


def fixture_checks_passed(report):
    """Exact expected fixture behavior only; this is no client pass threshold."""
    metrics = report["metrics"]
    citations = metrics["citations"]
    retrieval = metrics["policyRetrieval"]
    return (
        metrics["failedCases"] == 0
        and metrics["exactFactCases"] == metrics["cases"]
        and metrics["referral"]["correctCases"] == metrics["cases"]
        and citations["correctExpectedFactCitations"] == citations["expectedFactCitations"]
        and citations["correctEmittedFactCitations"] == citations["emittedFactCitations"]
        and retrieval["correctPassages"] == retrieval["expectedPassages"]
    )


def _revision():
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unavailable"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("eval/results/fixture-evaluation.json"))
    args = parser.parse_args(argv)
    report = evaluate(load_cases())
    source_paths = sorted(path for root in (Path("poc/wayfarer_ai"), Path("eval")) for path in root.rglob("*.py") if "__pycache__" not in path.parts)
    source_paths += [Path("poc/prompts/extraction-v1.txt"), Path("poc/requirements.lock")]
    source_hashes = {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in source_paths}
    report["sourceFingerprints"] = {"algorithm": "sha256", "files": source_hashes, "aggregate": _fingerprint(source_hashes)}
    report["environment"] = {"python": platform.python_version(), "pydantic": importlib.metadata.version("pydantic"), "baseGitRevision": _revision(), "sourceState": "Local working tree; dataset and configuration fingerprints identify these measurements"}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"report": str(args.output), "mode": "fixture", "cases": report["metrics"]["cases"], "failedCases": report["metrics"]["failedCases"], "exactFactCases": report["metrics"]["exactFactCases"], "correctReferralCases": report["metrics"]["referral"]["correctCases"]}))
    return 0 if fixture_checks_passed(report) else 1


if __name__ == "__main__":
    raise SystemExit(main())
