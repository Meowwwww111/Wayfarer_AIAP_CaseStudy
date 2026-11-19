"""Independent, offline exact-cent scoring of frozen fictional claim results.

Only this evaluator reads checked_claims.csv. It imports no processing modules
and never calls a provider. Label-bearing reports belong outside run artifacts.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from decimal import Decimal
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
import tempfile
import zipfile

MAX_CSV_BYTES = 1024 * 1024
MAX_PREDICTION_BYTES = 16 * 1024 * 1024
MAX_ARCHIVE_BYTES = 128 * 1024 * 1024
MAX_ENTRIES = 10000
MAX_RECORDS = 10000
MAX_AMOUNT = Decimal("1000000000.00")
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_MONEY = re.compile(r"[0-9]{1,10}(?:\.[0-9]{1,2})?\Z")
_TARGET = re.compile(r"(?:0(?:\.[0-9]{1,8})?|\.[0-9]{1,8}|1(?:\.0{1,8})?)\Z")
_ERROR_CODES = {
    "INVALID_EXPECTED_SOURCE", "EXPECTED_SOURCE_TOO_LARGE", "EXPECTED_SOURCE_AMBIGUOUS",
    "INVALID_EXPECTED_CSV", "DUPLICATE_EXPECTED_CLAIM", "INVALID_EXPECTED_AMOUNTS",
    "INVALID_PREDICTIONS", "PREDICTIONS_TOO_LARGE", "INVALID_TARGET", "INVALID_OUTPUT_PATH",
    "REPORT_WRITE_FAILED", "EVALUATION_FAILED",
}


class WorkflowEvaluationError(ValueError):
    """A closed diagnostic code; raw data and OS/provider errors are never echoed."""

    def __init__(self, code):
        super().__init__(code if code in _ERROR_CODES else "EVALUATION_FAILED")


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _valid_id(value) -> bool:
    return type(value) is str and _IDENTIFIER.fullmatch(value) is not None


def _amount(value) -> Decimal | None:
    if type(value) is not str or _MONEY.fullmatch(value) is None:
        return None
    amount = Decimal(value)
    return amount if amount <= MAX_AMOUNT else None


def _read_file(path: Path, limit: int, code: str) -> bytes:
    try:
        with path.open("rb") as source:
            data = source.read(limit + 1)
    except OSError:
        raise WorkflowEvaluationError(code) from None
    if len(data) > limit:
        raise WorkflowEvaluationError("PREDICTIONS_TOO_LARGE" if code == "INVALID_PREDICTIONS" else "EXPECTED_SOURCE_TOO_LARGE")
    return data


def _checked_csv_bytes(path: Path) -> tuple[bytes, dict]:
    """Read only the answer CSV (and enclosing ZIP bytes), never evidence/PDFs."""
    try:
        if path.is_dir():
            candidates = []
            entries = 0

            def walk_error(_):
                raise WorkflowEvaluationError("INVALID_EXPECTED_SOURCE")

            for directory, children, filenames in os.walk(path, followlinks=False, onerror=walk_error):
                entries += len(children) + len(filenames)
                if entries > MAX_ENTRIES:
                    raise WorkflowEvaluationError("EXPECTED_SOURCE_TOO_LARGE")
                for filename in filenames:
                    if filename == "checked_claims.csv":
                        candidate = Path(directory) / filename
                        if candidate.is_symlink():
                            raise WorkflowEvaluationError("INVALID_EXPECTED_SOURCE")
                        candidates.append(candidate)
            if len(candidates) != 1:
                raise WorkflowEvaluationError("EXPECTED_SOURCE_AMBIGUOUS" if candidates else "INVALID_EXPECTED_SOURCE")
            return _read_file(candidates[0], MAX_CSV_BYTES, "INVALID_EXPECTED_SOURCE"), {"sourceKind": "directory"}
        if path.suffix.lower() == ".csv":
            return _read_file(path, MAX_CSV_BYTES, "INVALID_EXPECTED_SOURCE"), {"sourceKind": "csv"}
        raw = _read_file(path, MAX_ARCHIVE_BYTES, "INVALID_EXPECTED_SOURCE")
        candidates = []
        budget = {"entries": 0, "bytes": 0}

        def visit(data, depth):
            if depth > 3:
                raise WorkflowEvaluationError("EXPECTED_SOURCE_TOO_LARGE")
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                members = archive.infolist()
                budget["entries"] += len(members)
                if budget["entries"] > MAX_ENTRIES:
                    raise WorkflowEvaluationError("EXPECTED_SOURCE_TOO_LARGE")
                for member in members:
                    if member.is_dir():
                        continue
                    name = PurePosixPath(member.filename)
                    is_csv = name.name == "checked_claims.csv"
                    is_zip = name.suffix.lower() == ".zip"
                    if not (is_csv or is_zip):
                        continue
                    if len(member.filename) > 1024 or name.is_absolute() or ".." in name.parts or "\\" in member.filename:
                        raise WorkflowEvaluationError("INVALID_EXPECTED_SOURCE")
                    limit = MAX_CSV_BYTES if is_csv else MAX_ARCHIVE_BYTES
                    if member.file_size > limit or member.flag_bits & 1:
                        raise WorkflowEvaluationError("EXPECTED_SOURCE_TOO_LARGE")
                    budget["bytes"] += member.file_size
                    if budget["bytes"] > 2 * MAX_ARCHIVE_BYTES:
                        raise WorkflowEvaluationError("EXPECTED_SOURCE_TOO_LARGE")
                    with archive.open(member) as source:
                        content = source.read(limit + 1)
                    if len(content) > limit:
                        raise WorkflowEvaluationError("EXPECTED_SOURCE_TOO_LARGE")
                    if is_csv:
                        candidates.append(content)
                        if len(candidates) > 1:
                            raise WorkflowEvaluationError("EXPECTED_SOURCE_AMBIGUOUS")
                    else:
                        visit(content, depth + 1)

        visit(raw, 0)
        if len(candidates) != 1:
            raise WorkflowEvaluationError("INVALID_EXPECTED_SOURCE")
        return candidates[0], {"sourceKind": "zip", "sourceContainerSha256": _digest(raw)}
    except WorkflowEvaluationError:
        raise
    except Exception:
        # Archive codecs have distinct exception types (zlib, bz2 and lzma).
        # The input boundary must not leak their diagnostics or file paths.
        raise WorkflowEvaluationError("INVALID_EXPECTED_SOURCE") from None


def _parse_expected(data: bytes) -> dict[str, str]:
    try:
        rows = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
        header = next(rows)
        if not header or len(header) > 128 or len(set(header)) != len(header) or not {"claim_id", "correct_sgd"}.issubset(header):
            raise WorkflowEvaluationError("INVALID_EXPECTED_CSV")
        id_index, amount_index = header.index("claim_id"), header.index("correct_sgd")
        expected = {}
        for row in rows:
            if len(row) != len(header) or len(expected) >= MAX_RECORDS:
                raise WorkflowEvaluationError("INVALID_EXPECTED_CSV")
            claim_id, value = row[id_index], row[amount_index]
            amount = _amount(value)
            if not _valid_id(claim_id) or amount is None:
                raise WorkflowEvaluationError("INVALID_EXPECTED_CSV")
            if claim_id in expected:
                raise WorkflowEvaluationError("DUPLICATE_EXPECTED_CLAIM")
            expected[claim_id] = format(amount, ".2f")
        if not expected:
            raise WorkflowEvaluationError("INVALID_EXPECTED_CSV")
        return expected
    except WorkflowEvaluationError:
        raise
    except (UnicodeError, csv.Error, StopIteration):
        raise WorkflowEvaluationError("INVALID_EXPECTED_CSV") from None


def load_expected_amounts(path) -> dict[str, str]:
    """Load bounded, unique, nonnegative exact-cent fictional checked answers."""
    data, _ = _checked_csv_bytes(Path(path))
    return _parse_expected(data)


def score_amounts(predictions: list[dict], expected: dict[str, str], *, target="0.99") -> dict:
    """Score every expected claim; malformed, missing and duplicate outputs lose.

    Counts are by expected claim except duplicatePredictions (surplus rows),
    extraPredictions and invalidPredictions (all such rows). Failed counts are
    present, unique expected outputs that cannot provide an eligible amount.
    Missing, failed and duplicateClaims are disjoint and remain in the accuracy
    denominator. Extras are reported separately from that expected denominator.
    """
    if type(predictions) is not list or len(predictions) > MAX_RECORDS:
        raise WorkflowEvaluationError("INVALID_PREDICTIONS")
    if type(expected) is not dict or not 1 <= len(expected) <= MAX_RECORDS:
        raise WorkflowEvaluationError("INVALID_EXPECTED_AMOUNTS")
    truth = {}
    for claim_id, value in expected.items():
        amount = _amount(value)
        if not _valid_id(claim_id) or amount is None:
            raise WorkflowEvaluationError("INVALID_EXPECTED_AMOUNTS")
        truth[claim_id] = amount
    if type(target) is not str or _TARGET.fullmatch(target) is None:
        raise WorkflowEvaluationError("INVALID_TARGET")
    target_value = Decimal(target)
    try:
        prediction_bytes = _canonical(predictions)
    except (ValueError, TypeError, RecursionError, UnicodeError):
        raise WorkflowEvaluationError("INVALID_PREDICTIONS") from None
    if len(prediction_bytes) > MAX_PREDICTION_BYTES:
        raise WorkflowEvaluationError("PREDICTIONS_TOO_LARGE")

    grouped = defaultdict(list)
    invalid = 0
    for entry in predictions:
        if not isinstance(entry, dict) or not _valid_id(entry.get("claim_id")):
            invalid += 1
            continue
        status = entry.get("status")
        amount = _amount(entry.get("calculated_amount"))
        eligible = type(status) is str and status in ("ReviewReady", "Superseded") and amount is not None
        abstained = status == "NeedsInformation" and entry.get("calculated_amount") is None
        if not eligible and not abstained:
            invalid += 1
        grouped[entry["claim_id"]].append((amount, eligible, abstained))

    metrics = {"correctCount": 0, "totalExpected": len(truth), "missing": 0, "failed": 0,
               "duplicateClaims": 0, "duplicatePredictions": sum(len(rows) - 1 for rows in grouped.values()),
               "extraClaims": sum(claim_id not in truth for claim_id in grouped),
               "extraPredictions": sum(len(rows) for claim_id, rows in grouped.items() if claim_id not in truth),
               "invalidPredictions": invalid, "abstained": 0, "underpayments": 0, "overpayments": 0}
    cases = []
    for claim_id, expected_amount in sorted(truth.items()):
        rows = grouped.get(claim_id, [])
        calculated = None
        if not rows:
            outcome = "Missing"
            metrics["missing"] += 1
        elif len(rows) > 1:
            outcome = "Duplicate"
            metrics["duplicateClaims"] += 1
        elif not rows[0][1]:
            outcome = "Abstained" if rows[0][2] else "Failed"
            metrics["failed"] += 1
            metrics["abstained"] += int(rows[0][2])
        else:
            calculated = rows[0][0]
            if calculated == expected_amount:
                outcome = "Correct"
                metrics["correctCount"] += 1
            elif calculated < expected_amount:
                outcome = "Underpayment"
                metrics["underpayments"] += 1
            else:
                outcome = "Overpayment"
                metrics["overpayments"] += 1
        cases.append({"claim_id": claim_id, "expected_amount": format(expected_amount, ".2f"),
                      "calculated_amount": format(calculated, ".2f") if calculated is not None else None,
                      "outcome": outcome, "correct": outcome == "Correct"})
    metrics.update(accuracy=metrics["correctCount"] / len(truth),
                   target=str(target_value),
                   observedTargetMet=Decimal(metrics["correctCount"]) >= target_value * len(truth))
    normalized_expected = {claim_id: format(amount, ".2f") for claim_id, amount in truth.items()}
    return {
        "schemaVersion": "wayfarer-amount-evaluation-v1",
        "dataset": {"classification": "fictional", "split": "development", "independentHoldout": False,
                    "productionQualified": False, "expectedClaimCount": len(truth),
                    "accuracyPercentagePointsPerClaim": 100 / len(truth)},
        "metrics": metrics,
        "scorer": {"method": "deterministic-exact-cents", "externalProviderCalls": 0, "modelJudgeRequired": False,
                   "providerCallScope": "This scorer only; prediction-generation usage is not measured here."},
        "fingerprints": {"predictionsSha256": _digest(prediction_bytes),
                         "predictionHashScope": "canonical prediction list",
                         "expectedAmountsSha256": _digest(_canonical(normalized_expected))},
        "limitations": [
            "This is an exposed fictional development benchmark, not an independent holdout or production qualification.",
            "Claims may be related; the records do not establish independent population reliability.",
            "With thirty records each claim moves observed accuracy by about 3.33 percentage points; 30/30 meets an observed 99% target but does not establish 99% reliability.",
            "Missing, failed, abstaining and duplicate expected claims remain wrong in the full expected-claim denominator; extra outputs are counted separately.",
            "Fingerprints bind observed artifacts; they do not prove an independent historical freeze or lack of prior label exposure.",
        ],
        "cases": cases,
    }


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise WorkflowEvaluationError("INVALID_PREDICTIONS")
        result[key] = value
    return result


def _invalid_json_constant(_):
    raise WorkflowEvaluationError("INVALID_PREDICTIONS")


def _write_report(output: Path, report):
    temporary = None
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, prefix=".amount-evaluation-", delete=False) as destination:
            temporary = Path(destination.name)
            json.dump(report, destination, indent=2, sort_keys=True, allow_nan=False)
            destination.write("\n")
            destination.flush()
            os.fsync(destination.fileno())
        os.replace(temporary, output)
    except (OSError, ValueError, TypeError):
        raise WorkflowEvaluationError("REPORT_WRITE_FAILED") from None
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Score frozen fictional development predictions against exact checked cents, without provider calls.")
    parser.add_argument("--predictions", required=True, type=Path)
    parser.add_argument("--data-pack", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--target", default="0.99")
    args = parser.parse_args(argv)
    try:
        output, predictions_path, source = args.output.resolve(), args.predictions.resolve(), args.data_pack.resolve()
        if output in (predictions_path, source) or output.is_relative_to(predictions_path.parent) or (source.is_dir() and output.is_relative_to(source)):
            raise WorkflowEvaluationError("INVALID_OUTPUT_PATH")
        # Freeze/read all prediction bytes BEFORE consulting any checked answers.
        frozen = _read_file(predictions_path, MAX_PREDICTION_BYTES, "INVALID_PREDICTIONS")
        try:
            artifact = json.loads(frozen, object_pairs_hook=_unique_object, parse_constant=_invalid_json_constant)
        except (ValueError, UnicodeError, RecursionError):
            raise WorkflowEvaluationError("INVALID_PREDICTIONS") from None
        predictions = artifact.get("claims") if isinstance(artifact, dict) else artifact
        if type(predictions) is not list:
            raise WorkflowEvaluationError("INVALID_PREDICTIONS")
        expected_bytes, source_metadata = _checked_csv_bytes(source)
        expected = _parse_expected(expected_bytes)
        report = score_amounts(predictions, expected, target=args.target)
        report["fingerprints"].update(predictionsSha256=_digest(frozen), predictionHashScope="exact frozen input file bytes",
                                      expectedSourceSha256=_digest(expected_bytes))
        report["dataset"].update(source_metadata)
        _write_report(output, report)
        print(json.dumps({"correctCount": report["metrics"]["correctCount"], "totalExpected": report["metrics"]["totalExpected"],
                          "observedTargetMet": report["metrics"]["observedTargetMet"]}))
        return 0 if report["metrics"]["observedTargetMet"] else 1
    except WorkflowEvaluationError as error:
        print(json.dumps({"errorCode": str(error)}), file=sys.stderr)
        return 2
    except (OSError, ValueError, TypeError, RecursionError):
        print(json.dumps({"errorCode": "EVALUATION_FAILED"}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
