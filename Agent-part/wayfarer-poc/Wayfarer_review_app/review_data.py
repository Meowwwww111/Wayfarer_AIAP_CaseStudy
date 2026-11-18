"""Project saved reviews and serve narrowly scoped, raster-only evidence previews."""

import base64
import csv
import hashlib
import json
from pathlib import Path
import re
import sys

import pymupdf

# Reuse the protected readers already installed in the project.
PROJECT = Path(__file__).resolve().parent.parent
for package in ["Wayfarer_llm_comparison", "Wayfarer_baseline"]:
    if (PROJECT / package / "manifest_reader.py").is_file():
        sys.path.insert(0, str(PROJECT / package))
        break
from manifest_reader import CLOCK_PATTERNS, PROFILES, header_lines, one_match
from wayfarer_core.evidence import PASSPORT, read_document, read_guest_count


ROLES = {"claim", "manifest", "rooming_list", "boarding_pass"}
FIELDS = ["claim_id", "tour_code", "status", "claimed_sgd", "calculated_sgd", "difference_sgd", "days", "region",
          "tour_leader_id", "hr_status", "applied_status", "daily_rate_sgd", "daily_allowance_sgd", "post_midnight_sgd",
          "large_group_sgd", "scheduled_departure", "guest_count", "sources", "missing", "flags", "replaced_by", "source",
          "pre_replacement", "pre_replacement_calculation_sgd", "pre_replacement_difference_sgd", "difference_basis",
          "next_action", "run_status", "run_reason", "run_id", "model", "model_calls", "elapsed_seconds", "prompt_tokens",
          "completion_tokens", "cached_prompt_tokens", "unknown_usage_calls", "model_cost_usd", "tool_events",
          "complete_review_pass", "reference_versions", "shared_reader_seconds"]
STATUSES = {"ready_for_review", "needs_information", "needs_manual_review", "processing_incomplete", "replaced", "needs_fresh_review"}


class ViewError(Exception):
    """A safe, user-readable message with no PDF body or exception details."""


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def choose_report(project_root):
    outputs = project_root / "outputs"
    latest = outputs / "comparison_latest.json"
    fixed = sorted(outputs.glob("*_review_fixed.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if latest.is_file():
        original_hash = digest(latest)
        for candidate in fixed:
            try:
                metadata = json.loads(candidate.read_text(encoding="utf-8"))["presentation_fix"]
                if metadata["source_report_sha256"] == original_hash:
                    return candidate
            except (ValueError, KeyError, OSError):
                continue
        return latest
    if fixed:
        return fixed[0]
    fallback = outputs / "baseline_results.json"
    if fallback.is_file():
        return fallback
    raise ViewError("No saved results found. Add a saved report to outputs, or pass --results PATH.")


def inside_claims(data_root, relative, claim_id):
    relative = Path(relative)
    if relative.is_absolute() or len(relative.parts) != 2 or relative.parts[0] != claim_id or ".." in relative.parts:
        raise ViewError("This source is outside the selected claim.")
    root = (data_root / "claims").resolve()
    path = root / relative
    if path.is_symlink() or path.parent.is_symlink() or not path.resolve().is_relative_to(root):
        raise ViewError("This source is outside the selected claim.")
    return path


class ReviewStore:
    def __init__(self, project_root, data_root, report_path=None):
        self.project_root = Path(project_root)
        self.data_root = Path(data_root)
        self.explicit_report = Path(report_path) if report_path else None

    def load(self):
        path = self.explicit_report or choose_report(self.project_root)
        if not path.is_file() or path.stat().st_size > 20_000_000:
            raise ViewError("The saved report is missing or too large for this demo.")
        raw = path.read_bytes()
        try:
            report = json.loads(raw)
        except (ValueError, UnicodeError):
            raise ViewError("Choose a full JSON report, rather than a JSONL per-claim log.") from None
        if not isinstance(report, dict) or not isinstance(report.get("results"), list) or not 1 <= len(report["results"]) <= 500:
            raise ViewError("The file is not a supported saved review report.")
        return path, hashlib.sha256(raw).hexdigest(), report

    def public(self):
        path, report_id, report = self.load()
        hashes = report.get("reference_versions", {})
        changed_references = []
        missing_references = []
        for name, expected in hashes.items():
            if Path(name).name != name:
                raise ViewError("A reference filename in the saved report is invalid.")
            source = self.data_root / name
            if not source.is_file():
                missing_references.append(name)
            elif digest(source) != expected:
                changed_references.append(name)
        tours = {}
        assignment = self.data_root / "tour_assignments.csv"
        if assignment.is_file() and not changed_references and not missing_references:
            with assignment.open(encoding="utf-8-sig", newline="") as stream:
                tours = {row["tour_code"]: row for row in csv.DictReader(stream)}
        rows = []
        for index, original in enumerate(report["results"]):
            if not isinstance(original, dict) or not re.fullmatch(r"C-\d{4}", str(original.get("claim_id", ""))):
                raise ViewError("A claim identifier in the saved report is invalid.")
            row = {key: original.get(key) for key in FIELDS}
            if original.get("payment_approved") is True:
                raise ViewError("This demo supports prepared reviews, not payment approval records.")
            row.update(id="r" + str(index), approach=original.get("approach", report.get("approach", "python")),
                       repeat=original.get("repeat", 1), payment_approved=False)
            if row["status"] not in STATUSES:
                row["status"] = "needs_manual_review"
            documents = original.get("evidence", {}).get("documents", [])
            row["documents"] = [{key: doc.get(key) for key in ["document", "role", "pages", "sha256"]}
                                for doc in documents if isinstance(doc, dict) and doc.get("role") in ROLES]
            changed, missing = [], []
            for doc in row["documents"]:
                source = inside_claims(self.data_root, doc["document"], row["claim_id"])
                if not source.is_file():
                    missing.append(doc["role"])
                elif digest(source) != doc["sha256"]:
                    changed.append(doc["role"])
            row["freshness"] = "changed" if changed or changed_references else "unavailable" if missing or missing_references else "unchanged" if row["documents"] else "unavailable"
            row["changed_sources"] = changed + changed_references
            row["unavailable_sources"] = missing + missing_references
            row["display_status"] = "needs_fresh_review" if row["freshness"] == "changed" else row["status"]
            tour = tours.get(row.get("tour_code"), {})
            row["leader_name"] = tour.get("tour_leader_name") or row.get("tour_leader_id") or "Tour leader"
            row["tour_name"] = tour.get("tour_name") or row.get("tour_code") or "Tour details unavailable"
            row["replacement_report_needs_repair"] = row["status"] == "replaced" and row.get("difference_basis") != "not_applicable_to_replaced_submission"
            rows.append(row)
        public = {"report_id": report_id, "report_filename": path.name, "batch_id": report.get("batch_id", report.get("run_id")),
                  "created_at_utc": report.get("created_at_utc"), "dataset": report.get("dataset", report.get("dataset_label", "Saved input set")),
                  "is_postprocessed": bool(report.get("presentation_fix")), "changed_references": changed_references,
                  "source_files_available": not missing_references, "rows": rows}
        self.ensure_safe(public)
        return public

    @staticmethod
    def ensure_safe(value):
        if PASSPORT.search(json.dumps(value, ensure_ascii=False)):
            raise ViewError("The saved content needs a sensitive-data review before display.")

    def preview(self, report_id, row_id, role):
        public = self.public()
        if public["report_id"] != report_id:
            raise ViewError("The saved report changed. Refresh the queue before opening a source.")
        if role not in ROLES:
            raise ViewError("This document role is not available.")
        row = next((row for row in public["rows"] if row["id"] == row_id), None)
        if row is None:
            raise ViewError("This claim is not in the selected report.")
        if row["freshness"] != "unchanged":
            raise ViewError("Sources changed or are unavailable. Rerun the review before previewing current documents.")
        documents = [doc for doc in row["documents"] if doc["role"] == role]
        if len(documents) != 1:
            raise ViewError("The source is missing or ambiguous. Finance needs to inspect it manually.")
        recorded = documents[0]
        path = inside_claims(self.data_root, recorded["document"], row["claim_id"])
        if digest(path) != recorded["sha256"]:
            raise ViewError("This source changed. Refresh and rerun the review.")
        try:
            registered = read_document(path, row["claim_id"])
        except Exception:
            raise ViewError("This document cannot be safely previewed by the registered reader.") from None
        if registered.role != role:
            raise ViewError("The document role does not match the independently recognised source.")
        output = {"document": recorded["document"], "role": role, "images": [], "facts": {}}
        with pymupdf.open(path) as pdf:
            if role == "manifest":
                flight = registered.flight
                page = pdf[0]
                bound = PROFILES[flight["layout"]][2]
                heading = pymupdf.Rect(0, 0, page.rect.width, bound)
                lines = header_lines(page, bound)
                match, _ = one_match(lines, CLOCK_PATTERNS[flight["layout"]])
                # search_for can return adjacent rectangles for a wrapped label.
                rectangles = page.search_for(match.group(0), clip=heading)
                if not rectangles:
                    raise ViewError("The scheduled-departure image needs manual checking.")
                clip = pymupdf.Rect(rectangles[0])
                for rectangle in rectangles[1:]:
                    clip |= rectangle
                if clip.height > 50 or clip.y1 > bound:
                    raise ViewError("The scheduled-departure image cannot be safely isolated.")
                output["images"].append(self.image(page, clip, "Scheduled departure from the manifest", 1))
                output["facts"] = {key: flight[key] for key in ["tour_code", "flight_number", "departure_date", "scheduled_departure",
                                                                "origin_iata", "destination_iata", "time_basis", "time_zone"]}
                output["notice"] = "Flight fields only. The passenger list is not displayed. Eligibility uses scheduled departure."
            elif role == "rooming_list":
                try:
                    guest = read_guest_count(registered)
                except Exception:
                    raise ViewError("The printed guest total needs manual checking.") from None
                source = guest["source"]
                page = pdf[source["page"] - 1]
                clip = pymupdf.Rect(source["bbox"])
                output["images"].append(self.image(page, clip, "Printed first-hotel guest total", source["page"]))
                output["facts"] = {"guest_count": guest["guest_count"], "tour_code": row["tour_code"]}
                output["notice"] = "Printed total only. The guest list is not displayed. Children count; the leader is excluded."
            else:
                if len(pdf) > 3:
                    raise ViewError("This document needs manual inspection because it exceeds the preview page limit.")
                for index, page in enumerate(pdf):
                    output["images"].append(self.image(page, page.rect, "Submitted claim" if role == "claim" else "Boarding passes", index + 1))
                output["notice"] = ("Check the submitted amount and every explicit Ops amendment."
                                    if role == "claim" else "Inspect traveller identity, dates and both journeys. The automated review checks presence only.")
        self.ensure_safe({key: value for key, value in output.items() if key != "images"})
        return output

    @staticmethod
    def image(page, clip, label, number):
        # Raster output carries no hidden PDF text layer or attachments.
        text = page.get_text(clip=clip)
        if PASSPORT.search(text):
            raise ViewError("The selected source area needs a sensitive-data review.")
        scale = min(2.0, 1250 / max(clip.width, 1))
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=clip, alpha=False)
        return {"label": label, "page": number, "data_url": "data:image/png;base64," + base64.b64encode(pixmap.tobytes("png")).decode("ascii")}
