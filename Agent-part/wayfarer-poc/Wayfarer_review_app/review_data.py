"""Project saved reviews and serve narrowly scoped, raster-only evidence previews."""

import base64
import csv
import hashlib
import json
from pathlib import Path
import re
import sys

import pymupdf
from openpyxl import load_workbook

# Reuse the protected readers already installed in the project.
PROJECT = Path(__file__).resolve().parent.parent
for package in ["Wayfarer_llm_comparison", "Wayfarer_baseline"]:
    if (PROJECT / package / "manifest_reader.py").is_file():
        sys.path.insert(0, str(PROJECT / package))
        break
from manifest_reader import CLOCK_PATTERNS, PROFILES, header_lines, one_match
from wayfarer_core.evidence import PASSPORT, read_document, read_guest_count
from wayfarer_core.references import money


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


def daily_basis(row, tour):
    """Explain the saved calculation; do not create a new entitlement."""
    changes = {flag.get("field"): flag for flag in (row.get("flags") or []) if flag.get("code") == "ops_amendment"}
    official_name = tour.get("tour_name")
    figures = re.findall(r"\b(\d{1,2})D(?:\d+N)?\b", official_name or "", re.I)
    official_days = int(figures[0]) if len(figures) == 1 else None
    days = row.get("days")
    if official_days is not None and days == official_days:
        days_text = f'“{official_name}” contains {official_days}D, so {official_days} tour days are used. D means days; N means nights.'
    elif official_days is not None:
        days_text = f'The official name is “{official_name}” ({official_days} days). Check the saved day count before relying on this calculation.'
    else:
        days_text = "The current official tour name is unavailable. The day count below belongs to the saved review and needs source checking."
    region = row.get("region") or "Region pending"
    prefix = (row.get("tour_code") or "")[:2]
    region_text = f"The tour code starts with {prefix}, which selects the {region} rate region."
    hr, applied = row.get("hr_status"), row.get("applied_status")
    title = lambda value: str(value or "pending").title()
    if "status" in changes:
        change = changes["status"]
        status_text = f"HR records {title(hr)}. Ops explicitly amended {title(change['old_value'])} to {title(change['new_value'])} on the claim; {title(applied)} is used."
    else:
        status_text = f"The saved HR status is {title(hr)}; the applied status is {title(applied)}."
    sources = row.get("sources") or {}
    rate_source = sources.get("applied_rate") or sources.get("rate") or {}
    rate = row.get("daily_rate_sgd")
    formatted_rate = "S$" + format(money(rate), ".2f") if rate is not None else "A pending rate"
    if "daily_rate" in changes:
        change = changes["daily_rate"]
        rate_text = f"Ops explicitly amended the daily rate from S${format(money(change['old_value']), '.2f')} to S${format(money(change['new_value']), '.2f')}. The amended rate is used."
    else:
        rate_text = f"{formatted_rate} per day is the {region} / {title(applied)} rate recorded for this review."
    return {"days_text": days_text, "region_text": region_text, "status_text": status_text,
            "rate_text": rate_text, "rate_source": rate_source,
            "has_status_override": "status" in changes, "has_rate_override": "daily_rate" in changes,
            "reference_context_available": bool(official_name), "official_tour_days": official_days}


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
        if not path.is_file():
            raise ViewError("Saved report not found: " + path.name + ". Check the filename and folder passed with --results.")
        if path.stat().st_size > 20_000_000:
            raise ViewError("The saved report exceeds this demo's 20 MB limit.")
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
            row["daily_allowance_basis"] = daily_basis(row, tour) if row["status"] != "replaced" else None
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

    def reference(self, report_id, row_id, kind):
        """Return only the active tour/leader/rate fields, never an entire export."""
        public = self.public()
        if public["report_id"] != report_id:
            raise ViewError("The saved report changed. Refresh the queue before opening a reference.")
        row = next((item for item in public["rows"] if item["id"] == row_id), None)
        if row is None or kind not in {"tour", "hr", "rate", "policy"}:
            raise ViewError("Select a reference from the current claim.")
        if row["freshness"] != "unchanged":
            raise ViewError("Sources changed or are unavailable. Rerun the review before relying on current references.")
        _, _, report = self.load()
        versions = report.get("reference_versions", {})

        def path_for(name):
            path = self.data_root / name
            if name not in versions or not path.is_file() or digest(path) != versions[name]:
                raise ViewError("The recorded reference version is unavailable or changed.")
            return path

        def csv_row(name, key, value):
            with path_for(name).open(encoding="utf-8-sig", newline="") as stream:
                matches = [(index, record) for index, record in enumerate(csv.DictReader(stream), 2) if record.get(key) == value]
            if len(matches) != 1:
                raise ViewError("The reference row is missing or ambiguous.")
            return matches[0]

        if kind == "tour":
            number, record = csv_row("tour_assignments.csv", "tour_code", row["tour_code"])
            result = {"title": "Official tour assignment", "source": f"tour_assignments.csv · row {number}",
                      "fields": {label: record.get(key, "Not recorded") for label, key in [
                          ("Tour code", "tour_code"), ("Official tour name", "tour_name"), ("Destination", "destination"),
                          ("Start date", "start_date"), ("End date", "end_date"), ("Assigned leader", "tour_leader_name"), ("Leader ID", "tour_leader_id")]},
                      "notice": "Payable days follow the D figure in the official tour name."}
        elif kind == "hr":
            _, assignment = csv_row("tour_assignments.csv", "tour_code", row["tour_code"])
            if assignment.get("tour_leader_id") != row["tour_leader_id"]:
                raise ViewError("The saved leader does not match the official tour assignment.")
            number, record = csv_row("hr_tour_leaders.csv", "tour_leader_id", assignment["tour_leader_id"])
            result = {"title": "Assigned leader's HR record", "source": f"hr_tour_leaders.csv · row {number}",
                      "fields": {"Leader ID": record["tour_leader_id"], "Name": record.get("name", "Not recorded"),
                                 "HR status": record["status"].title(), "Applied status in review": str(row.get("applied_status") or "Pending").title()},
                      "notice": "An explicit Ops amendment on the submitted claim can override the HR status under the supplied Finance rules."}
        elif kind == "rate":
            source = (row.get("sources") or {}).get("applied_rate") or {}
            if source.get("document") != "master_rate_sheet.xlsx":
                raise ViewError("This rate comes from an explicit Ops amendment. Open the submitted claim to inspect the note.")
            cell = source.get("cell", "")
            if source.get("sheet") != "Rates" or not re.fullmatch(r"[BC][678]", cell):
                raise ViewError("The saved daily-rate cell needs manual checking.")
            book = load_workbook(path_for("master_rate_sheet.xlsx"), read_only=True, data_only=True)
            try:
                sheet = book["Rates"]
                region, status, amount = sheet["A" + cell[1:]].value, sheet[cell[0] + "5"].value, money(sheet[cell].value)
                if region != row["region"] or str(status).lower() != row["applied_status"] or amount != money(row["daily_rate_sgd"]):
                    raise ViewError("The rate-sheet cell does not support the saved region, status and rate.")
                result = {"title": "Daily rate from the master sheet", "source": f"master_rate_sheet.xlsx · Rates!{cell}",
                          "fields": {"Rate region": region, "Leader status": status, "Daily rate": "S$" + format(amount, ".2f")},
                          "notice": "The daily allowance is the payable tour days multiplied by this rate. Extras are checked separately."}
            finally:
                book.close()
        else:
            text = path_for("allowance_policy.md").read_text(encoding="utf-8")
            section = re.search(r"(?ms)^## 4\..*?(?=^## 5\.)", text)
            if not section:
                raise ViewError("The daily-allowance policy section needs manual checking.")
            result = {"title": "Daily allowance policy", "source": "allowance_policy.md · section 4",
                      "fields": {"Policy text": section.group(0).strip()}, "notice": "This is the supplied policy version recorded with the review."}
        self.ensure_safe(result)
        return result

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
