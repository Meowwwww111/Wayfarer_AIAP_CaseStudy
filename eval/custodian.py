"""Custodian-run evaluation with frozen versions and one atomic final attempt.

The ledger path is supplied by the trusted operator, never by a case/manifest.
Existing records (including in-progress/failed records) always block a rerun.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import secrets
from typing import Literal

from pydantic import ValidationError
from poc.wayfarer_ai.contracts import Identifier, Digest
from .datasets import DatasetError, MetadataModel, canonical_copy, case_digest, dataset_fingerprint, load_dataset, prepare_dataset, reauthorize_dataset


class FrozenVersion(MetadataModel):
    version: Identifier
    digest: Digest


class CustodianFrozenConfig(MetadataModel):
    schemaVersion: Literal["evaluation-freeze-v1"] = "evaluation-freeze-v1"
    extraction: FrozenVersion
    prompt: FrozenVersion
    configuration: FrozenVersion
    provider: FrozenVersion
    policy: FrozenVersion
    harness: FrozenVersion
    evaluator: FrozenVersion

    def fingerprint(self):
        return case_digest(_parse_freeze(self).model_dump(warnings=False))


def _parse_freeze(value):
    try:
        if isinstance(value, CustodianFrozenConfig):
            value = value.model_dump(warnings=False)
        return CustodianFrozenConfig.model_validate(canonical_copy(value))
    except (ValidationError, TypeError, ValueError):
        raise DatasetError("FREEZE_REQUIRED") from None


class AtomicRunLedger:
    def __init__(self, path):
        self.path = Path(path)
        self._reservation = None

    def claim(self, dataset_fingerprint, freeze_fingerprint):
        # Validate both digests before touching the trusted operator-selected path.
        try:
            from pydantic import TypeAdapter
            dataset_fingerprint = TypeAdapter(Digest).validate_python(dataset_fingerprint)
            freeze_fingerprint = TypeAdapter(Digest).validate_python(freeze_fingerprint)
        except (ValidationError, TypeError, ValueError):
            raise DatasetError("LEDGER_FAILED") from None
        record = {"schemaVersion": "evaluation-ledger-v1", "datasetFingerprint": dataset_fingerprint, "freezeFingerprint": freeze_fingerprint, "reservationId": secrets.token_hex(16), "status": "in_progress"}
        try:
            descriptor = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            raise DatasetError("RUN_ALREADY_CLAIMED") from None
        except OSError:
            raise DatasetError("LEDGER_FAILED") from None
        try:
            with os.fdopen(descriptor, "w") as output:
                json.dump(record, output, sort_keys=True)
                output.write("\n")
                output.flush()
                os.fsync(output.fileno())
        except (OSError, ValueError):
            # Keep the reserved file even if a write failed: outcome is unknown.
            raise DatasetError("LEDGER_FAILED") from None
        self._reservation = record
        return canonical_copy(record)

    def _finish(self, additions):
        if self._reservation is None:
            raise DatasetError("LEDGER_FAILED")
        temporary = self.path.with_name(self.path.name + "." + secrets.token_hex(8) + ".tmp")
        try:
            if self.path.is_symlink() or self.path.stat().st_size > 4096:
                raise DatasetError("LEDGER_FAILED")
            current = json.loads(self.path.read_text())
            if current != self._reservation:
                raise DatasetError("LEDGER_FAILED")
            record = self._reservation | additions
            descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "w") as output:
                json.dump(record, output, sort_keys=True)
                output.write("\n")
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary, self.path)
            self._reservation = None
            return canonical_copy(record)
        except (OSError, ValueError, TypeError):
            raise DatasetError("LEDGER_FAILED") from None
        finally:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass

    def complete(self, report):
        failed = report.get("metrics", {}).get("failedCases")
        if type(failed) is not int or failed < 0:
            raise DatasetError("LEDGER_FAILED")
        return self._finish({"status": "complete", "reportDigest": case_digest(report), "failedCases": failed})

    def fail(self, code):
        return self._finish({"status": "failed", "errorCode": DatasetError(code).code})


def run_dataset(manifest, *, split, resolver, processor, authority=None,
                frozen=None, observed_fingerprint=None, ledger=None, mode="fixture",
                citation_resolver_factory=None):
    """Run admitted cases; final split reserves one attempt before case reads.

    A freeze digest comparison verifies the host-supplied observed fingerprint.
    The host/custodian must compute it from actual frozen artifacts; neither the
    manifest nor this function can establish unseen status independently.
    """
    manifest, metadata = prepare_dataset(manifest, split=split, authority=authority)
    freeze = _parse_freeze(frozen) if frozen is not None else None
    if split == "test":
        if freeze is None:
            raise DatasetError("FREEZE_REQUIRED")
        if not isinstance(ledger, AtomicRunLedger):
            raise DatasetError("LEDGER_FAILED")
    if freeze is not None and observed_fingerprint != freeze.fingerprint():
        raise DatasetError("FREEZE_MISMATCH")
    claimed = False
    if split == "test":
        ledger.claim(dataset_fingerprint(manifest), freeze.fingerprint())
        claimed = True
    try:
        loaded = load_dataset(manifest, split=split, resolver=resolver, authority=authority)
        if loaded.metadata.model_dump(warnings=False) != metadata.model_dump(warnings=False):
            raise DatasetError("DATASET_PERMISSION_DENIED")
        def guarded_processor(bundle):
            reauthorize_dataset(manifest, metadata, authority=authority)
            result = processor(bundle)
            reauthorize_dataset(manifest, metadata, authority=authority)
            return result
        from .run import evaluate
        report = evaluate(loaded.cases, processor=guarded_processor, mode=mode, dataset_metadata=loaded.metadata, citation_resolver_factory=citation_resolver_factory)
        reauthorize_dataset(manifest, metadata, authority=authority)
        if freeze is not None:
            report["freeze"] = {"fingerprint": freeze.fingerprint(), "versions": freeze.model_dump(warnings=False)}
        if claimed:
            # The report contains a safe receipt, not the ledger path or labels.
            report["custodianRun"] = {"status": "complete", "oneAttempt": True, "datasetFingerprint": dataset_fingerprint(manifest), "freezeFingerprint": freeze.fingerprint()}
            ledger.complete(report)
        return report
    except Exception as error:
        code = error.code if isinstance(error, DatasetError) else "EVALUATION_FAILED"
        if claimed:
            try:
                ledger.fail(code)
            except DatasetError:
                raise DatasetError("LEDGER_FAILED") from None
        raise DatasetError(code) from None
