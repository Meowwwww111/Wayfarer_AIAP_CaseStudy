"""Read permitted flight fields from the six development manifest layouts."""

import argparse
import json
import re
from datetime import datetime
from pathlib import Path

import pymupdf as fitz


# PDF points from the top of page 1. These bounds were checked on development
# files. They cover the flight heading and end before the passenger table.
PROFILES = {
    "straits_orient": ("STRAITS ORIENT", "GROUP PASSENGER MANIFEST", 187),
    "lotus_bay": ("LOTUS BAY", "GROUP PASSENGER LIST", 149),
    "lumio": ("LUMIO AIRWAYS", "GROUP MANIFEST", 142),
    "kumo": ("KUMO AIR", "GROUP MANIFEST", 142),
    "equinox_pacific": ("EQUINOX PACIFIC", "PASSENGER NAME LIST", 107),
    "tasman_crest": ("TASMAN CREST", "GROUP BOOKING MANIFEST", 121),
}

CLOCK_PATTERNS = {
    "straits_orient": r"Scheduled departure\s+(\d{1,2}:\d{2}\s*[AP]M)",
    "lotus_bay": r"Scheduled departure\s+(\d{1,2}[.:]\d{2})",
    "lumio": r"Scheduled departure:\s*\d{1,2}\s+[A-Z]{3}\s+\d{4}\s+(\d{2}:\d{2})",
    "kumo": r"\bETD:\s*(\d{2}:\d{2})\s+LT\b",
    "equinox_pacific": r"\bSTD\s+(\d{4})\b",
    "tasman_crest": r"\bat\s+(\d{1,2}:\d{2}\s*[AP]M)\s+\(scheduled\)",
}

DATE_PATTERNS = {
    "straits_orient": (r"\bDate\s+[^\n]*?(\d{1,2}\s+[A-Za-z]+\s+\d{4})", "%d %B %Y"),
    "lotus_bay": (r"\bFlight[^\n]*,\s*(\d{2}\.\d{2}\.\d{4})\.", "%d.%m.%Y"),
    "lumio": (r"Scheduled departure:\s*(\d{1,2}\s+[A-Z]{3}\s+\d{4})", "%d %b %Y"),
    "kumo": (r"\bDate:\s*(\d{2}[A-Z]{3}\d{4})\b", "%d%b%Y"),
    "equinox_pacific": (r"\bDATE\s+(\d{2}[A-Z]{3}\d{2})\b", "%d%b%y"),
    "tasman_crest": (r"\bDeparts\s+[^\n]*?(\d{1,2}\s+[A-Za-z]+\s+\d{4})\s+at\b", "%d %B %Y"),
}


class NeedsReview(Exception):
    """A fixed safe reason code, containing no source text."""


def header_lines(page, bottom):
    """Join cells on the same horizontal line inside a bounded region."""
    clip = fitz.Rect(0, 0, page.rect.width, bottom)
    cells = []
    for block in page.get_text("dict", clip=clip)["blocks"]:
        for line in block.get("lines", []):
            value = "".join(span["text"] for span in line["spans"]).strip()
            if value:
                cells.append((line["bbox"], value))
    rows = []
    for bounds, value in sorted(cells, key=lambda item: (round(item[0][1]), item[0][0])):
        if rows and abs(rows[-1]["bbox"][1] - bounds[1]) < 2:
            rows[-1]["text"] += " " + value
            box = rows[-1]["bbox"]
            rows[-1]["bbox"] = [min(box[0], bounds[0]), min(box[1], bounds[1]),
                                 max(box[2], bounds[2]), max(box[3], bounds[3])]
        else:
            rows.append({"text": value, "bbox": list(bounds)})
    return rows


def one_match(lines, pattern):
    matches = []
    for line in lines:
        for match in re.finditer(pattern, line["text"], re.IGNORECASE):
            matches.append((match, line["bbox"]))
    if len(matches) != 1:
        raise NeedsReview("missing_or_ambiguous_flight_field")
    return matches[0]


def clock_24(value):
    value = value.upper().replace(".", ":").strip()
    if re.search(r"[AP]M$", value):
        return datetime.strptime(re.sub(r"\s*([AP]M)$", r" \1", value), "%I:%M %p").strftime("%H:%M")
    if ":" not in value:
        value = value[:2] + ":" + value[2:]
    return datetime.strptime(value, "%H:%M").strftime("%H:%M")


def extract_flight_details(pdf_path):
    """Return typed flight data, or None for other document types.

    This function makes no API calls. It reads bounded heading regions in local
    memory and emits only the fields constructed below. It never returns raw
    PDF text, passenger rows, images, or a copy of the PDF.
    """
    with fitz.open(pdf_path) as document:
        if not document.page_count:
            raise NeedsReview("empty_pdf")
        page = document[0]
        title = page.get_text(clip=fitz.Rect(0, 0, page.rect.width, 118)).upper()
        profiles = [name for name, (airline, heading, _) in PROFILES.items()
                    if airline in title and heading in title]
        if not profiles:
            return None
        if len(profiles) != 1:
            raise NeedsReview("ambiguous_manifest_layout")
        layout = profiles[0]
        lines = header_lines(page, PROFILES[layout][2])
        evidence = {}

        def read(field, pattern):
            match, bounds = one_match(lines, pattern)
            evidence[field] = {"page": 1, "bbox": [round(v, 2) for v in bounds]}
            return match

        flight = read("flight_number", r"\bFLIGHT\s*:?\s*([A-Z]{2})\s*(\d{1,4})\b")
        tour = read("tour_code", r"\b((?:AS|AU|EU)-[A-Z]{3}-\d{4}-[A-Z])\b")
        time = read("scheduled_departure", CLOCK_PATTERNS[layout])
        date_pattern, date_format = DATE_PATTERNS[layout]
        date = read("departure_date", date_pattern)

        if layout in {"kumo", "equinox_pacific"}:
            route_pattern = r"\b(?:ROUTE|SECTOR)\s*:?\s*([A-Z]{3})\s*[-–]\s*([A-Z]{3})\b"
        else:
            route_pattern = r"\bFlight[^\n]*\(([A-Z]{3})\)[^\n]*\(([A-Z]{3})\)"
        if layout == "straits_orient":
            origin = read("origin_iata", r"\bFrom\s+[^\n]*\(([A-Z]{3})\)").group(1)
            destination = read("destination_iata", r"\bTo\s+[^\n]*\(([A-Z]{3})\)").group(1)
        else:
            route = read("route", route_pattern)
            origin, destination = route.group(1, 2)
        if origin.upper() != "SIN":
            raise NeedsReview("outbound_origin_not_singapore")
        try:
            scheduled = clock_24(time.group(1))
            day = datetime.strptime(date.group(1), date_format).date().isoformat()
        except ValueError:
            raise NeedsReview("invalid_departure_date_or_time") from None

        result = {
            "status": "ready", "layout": layout,
            "tour_code": tour.group(1).upper(),
            "flight_number": flight.group(1).upper() + " " + flight.group(2),
            "departure_date": day, "scheduled_departure": scheduled,
            "origin_iata": origin.upper(), "destination_iata": destination.upper(),
            "time_basis": "scheduled", "time_zone": "Asia/Singapore",
            "evidence": evidence,
        }
        return result


def process_claim(claim_folder):
    candidates = []
    for path in sorted(claim_folder.glob("*.pdf")):
        try:
            finding = extract_flight_details(path)
        except NeedsReview as error:
            return {"claim_id": claim_folder.name, "status": "needs_manual_review",
                    "reason": str(error)}
        except Exception:
            return {"claim_id": claim_folder.name, "status": "needs_manual_review",
                    "reason": "pdf_read_failed"}
        if finding is not None:
            # Only admit a conservative filename to the model-facing output.
            if re.search(r"[A-Z]\d{7}[A-Z]", path.name, re.IGNORECASE):
                return {"claim_id": claim_folder.name, "status": "needs_manual_review",
                        "reason": "source_filename_needs_review"}
            finding["source_document"] = claim_folder.name + "/" + path.name
            candidates.append(finding)
    if len(candidates) != 1:
        return {"claim_id": claim_folder.name, "status": "needs_manual_review",
                "reason": "manifest_missing_unrecognised_or_multiple"}
    return {"claim_id": claim_folder.name, **candidates[0]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--claims", required=True, type=Path, help="A claims folder from the development pack")
    parser.add_argument("--output", required=True, type=Path, help="Destination JSON of permitted flight fields")
    arguments = parser.parse_args()
    if not arguments.claims.is_dir():
        parser.error("The claims folder does not exist.")
    folders = sorted(p for p in arguments.claims.iterdir()
                     if p.is_dir() and re.fullmatch(r"C-\d{4}", p.name))
    if not folders:
        parser.error("No claim folders were found.")
    findings = [process_claim(folder) for folder in folders]
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(json.dumps(findings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    ready = sum(row["status"] == "ready" for row in findings)
    print(f"{ready} of {len(findings)} manifests produced permitted flight fields. "
          f"{len(findings) - ready} need manual review.")


if __name__ == "__main__":
    main()
