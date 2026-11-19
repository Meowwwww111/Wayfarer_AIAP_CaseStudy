"""Local, deterministic readers for the supplied development PDF templates.

Raw PDF text stays inside this module. A manifest is read ONLY by the bounded
flight-header reader. Public results contain typed facts and coordinates, never
passenger tables, guest lists, email bodies or full claim text.
"""

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import pymupdf

from manifest_reader import NeedsReview, extract_flight_details, header_lines
from .calculation import ClaimFacts, EvidenceReference, OpsAmendment
from .references import money


TOUR = r"\b(?:AS|AU|EU)-[A-Z]{3}-\d{4}-[A-Z]\b"
AMOUNT = r"(?<![\d.,+-])(?:S?\$\s*)?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{2})?(?![\d,]|\.\d)"
PASSPORT = re.compile(r"\b[A-Z]\d{7}[A-Z]\b", re.I)
OPS_NOTE = re.compile(r"\[amended\s+by\s+Ops,\s*was\s+([^\]]+)\]", re.I)
HOTEL = re.compile(r"rooming\s+list|guest\s+list|gruppenliste|zimmerliste|lista\s+de\s+huéspedes|liste\s+des\s+chambres", re.I)
MANIFEST = re.compile(r"\bmanifest\b|group\s+passenger\s+list|passenger\s+name\s+list", re.I)


def require(condition, reason):
    if not condition:
        raise NeedsReview(reason)


def amount_string(value):
    return format(money(re.sub(r"[S$\s,]", "", value)), ".2f")


@dataclass(frozen=True)
class Row:
    text: str
    page: int
    bbox: tuple


@dataclass
class RegisteredDocument:
    claim_id: str
    name: str
    role: str
    pages: int
    sha256: str
    rows: list = field(default_factory=list, repr=False)
    flight: dict | None = None
    facts: dict = field(default_factory=dict)

    @property
    def source(self):
        return f"{self.claim_id}/{self.name}"

    def citation(self, row=None):
        result = {"document": self.source, "page": row.page if row else 1}
        if row:
            result["bbox"] = [round(v, 2) for v in row.bbox]
        return result

    def reference(self, page=1):
        return EvidenceReference(document=self.source, page=page)

    def summary(self):
        return {"document": self.source, "role": self.role,
                "pages": self.pages, "sha256": self.sha256}


def read_document(path, claim_id):
    """Classify content, not filenames; reject unknown or sensitive layouts."""
    require(not path.is_symlink(), "document_symlink_not_allowed")
    require(not PASSPORT.search(path.name), "source_filename_needs_review")
    flight = extract_flight_details(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if flight is not None:
        # Do not call full-page text extraction for a recognised manifest.
        with pymupdf.open(path) as pdf:
            pages = len(pdf)
        return RegisteredDocument(claim_id, path.name, "manifest", pages, digest, flight=flight)
    with pymupdf.open(path) as pdf:
        require(0 < len(pdf) <= 10, "unsupported_document_length")
        # Recognise unknown manifest headings before attempting a whole-page read.
        title = pdf[0].get_text(clip=pymupdf.Rect(0, 0, pdf[0].rect.width, 210))
        if MANIFEST.search(title) and not re.search(r"\bclaim\b|boarding\s+pass", title, re.I):
            raise NeedsReview("unrecognised_manifest_layout")
        rows = [Row(row["text"], i + 1, tuple(row["bbox"]))
                for i, page in enumerate(pdf)
                for row in header_lines(page, page.rect.height)]
        require(rows, "scanned_or_empty_pdf_needs_review")
        text = "\n".join(row.text for row in rows)
        # Defence for this pack's passport format; not a universal PII detector.
        require(not PASSPORT.search(text), "unexpected_sensitive_content")
        heading = "\n".join(row.text for row in rows[:12])
        claim_heading = "\n".join(row.text for row in rows[:6])
        roles = []
        if (re.search(r"\bclaims?\b", claim_heading, re.I)
                or (re.search(TOUR, text) and re.search(r"dear\s+finance|hi\s+finance|I.?m\s+claiming|I\s+am\s+(?:also\s+)?claiming", text, re.I))):
            roles.append("claim")
        if not roles and re.search(r"boarding\s+pass", claim_heading, re.I):
            roles.append("boarding_pass")
        if not roles and (HOTEL.search(heading) or (
                re.search(r"hotel|hôtel|lodge|resort|albergo", heading, re.I)
                and re.search(TOUR, text) and re.search(r"\b(?:guests|pax)\b", text, re.I)
                and re.search(r"\b(?:rooms|room\s+type|twin|single|double)\b", text, re.I))):
            roles.append("rooming_list")
        require(len(roles) == 1, "unknown_or_ambiguous_document_role")
        return RegisteredDocument(claim_id, path.name, roles[0], len(pdf), digest, rows)


def tour_from_rows(document):
    values = set(re.findall(TOUR, "\n".join(row.text for row in document.rows)))
    require(len(values) == 1, "missing_or_conflicting_tour_code")
    return values.pop()


def read_guest_count(document):
    require(document.role == "rooming_list", "wrong_document_role_for_guest_total")
    matches = []
    patterns = [r"\b(?:group\s+guests|number\s+of\s+guests|guests(?:\s+in\s+house)?)\s*:?\s*(\d+)\b",
                r"\b(\d+)\s+(?:guests|pax)\b",
                r"\b(?:total\s+)?pax\s*:?\s*(\d+)\s*/\s*rooms\b",
                r"\btotal\s+pax\s*:?\s*(\d+)\b"]
    for row in document.rows:
        # Totals must reference the group/guests with a room total or explicit total
        # label. A table's per-room PAX value or number of rooms never qualifies.
        if not re.search(r"total|group\s+guests|rooms|camere|chambres|zimmer", row.text, re.I):
            continue
        for pattern in patterns:
            for match in re.finditer(pattern, row.text, re.I):
                matches.append((int(match.group(1)), row))
    unique = {(value, row.page, row.bbox): (value, row) for value, row in matches}
    require(len(unique) == 1, "missing_or_ambiguous_hotel_guest_total")
    value, row = next(iter(unique.values()))
    require(0 <= value <= 10000, "invalid_hotel_guest_total")
    return {"guest_count": value, "source": document.citation(row)}


def read_amendments(document):
    amendments = []
    for row in document.rows:
        notes = list(OPS_NOTE.finditer(row.text))
        if "ops" in row.text.lower() and "amend" in row.text.lower():
            require(len(notes) == 1, "unsupported_ops_annotation")
        for match in notes:
            before, after = row.text[:match.start()], row.text[match.end():]
            old = match.group(1).strip()
            status = re.search(r"\b(Staff|Freelancer)\s*$", before, re.I)
            if status:
                field_name, new = "status", status.group(1).lower()
                require(old.lower() in {"staff", "freelancer"}, "invalid_old_ops_status")
                old = old.lower()
            elif re.search(r"\btotal\b", before, re.I):
                candidates = re.findall(AMOUNT, after)
                require(len(candidates) == 1, "ambiguous_ops_total")
                field_name, new = "total", amount_string(candidates[0])
                old = amount_string(old)
            elif re.search(r"rate|allowance|" + TOUR, before, re.I):
                candidate = re.search(r"(" + AMOUNT + r")\s*$", before)
                require(candidate is not None, "ambiguous_ops_daily_rate")
                field_name, new = "daily_rate", amount_string(candidate.group(1))
                old = amount_string(old)
            else:
                raise NeedsReview("unsupported_ops_annotation")
            amendments.append(OpsAmendment(field=field_name, old_value=old,
                                          new_value=new, source=document.reference(row.page)))
    require(len({a.field for a in amendments}) == len(amendments), "conflicting_ops_annotations")
    return amendments


def read_claimed_amount(document):
    require(document.role == "claim", "wrong_document_role_for_claim")
    totals = []
    for row in document.rows:
        cleaned = OPS_NOTE.sub("", row.text)
        for match in re.finditer(r"\b(?:total(?:\s+(?:claimed|claim))?|amount\s+claimed)\s*[:=.\s]*"
                                 r"(" + AMOUNT + r")", cleaned, re.I):
            totals.append((amount_string(match.group(1)), row))
    if not totals:
        for row in document.rows:
            match = re.fullmatch(r"Claim\s*:\s*(" + AMOUNT + r")\s*", row.text, re.I)
            if match:
                totals.append((amount_string(match.group(1)), row))
    if totals:
        require(len(totals) == 1, "ambiguous_claimed_total")
        value, row = totals[0]
        return {"claimed_sgd": value, "method": "written_total", "sources": [document.citation(row)]}

    joined = "\n".join(row.text for row in document.rows)
    prose = list(re.finditer(r"\b(?:which\s+(?:comes\s+to|is)|comes\s+to)\s*(" + AMOUNT + r")", joined, re.I))
    if prose:
        require(len(prose) == 1, "ambiguous_claimed_total")
        match = prose[0]
        # A prose subtotal is not a final total if other positive items follow.
        tail = joined[match.end():]
        require(not re.search(r"\bplus\b|also\s+claiming|in\s+addition", tail, re.I), "prose_subtotal_needs_review")
        offset = 0
        sources = []
        for row in document.rows:
            end = offset + len(row.text)
            if offset < match.end() and end > match.start():
                sources.append(document.citation(row))
            offset = end + 1
        return {"claimed_sgd": amount_string(match.group(1)), "method": "explicit_prose_amount", "sources": sources}

    # No written total: sum explicit line items, never recalculate what the
    # claimant should have requested. Unsupported free-text maths needs a person.
    items = {}
    for row in document.rows:
        text = re.sub(r"^\s*(?:\d+[.)]|[•*-])\s*", "", row.text)
        match = re.match(r"(daily\s+allowance|allowance|post-midnight\s+departure|large\s+group)\b", text, re.I)
        if not match:
            continue
        name = match.group(1).lower()
        name = "daily" if name in {"daily allowance", "allowance"} else name
        require(name not in items, "ambiguous_claim_line_items")
        if re.search(r"\b(?:n/a|none|not\s+claimed)\b", text, re.I):
            value = "0.00"
        else:
            end = re.search(r"(?:=|:)\s*(" + AMOUNT + r")\s*$", text, re.I)
            require(end is not None, "unreadable_claim_line_item")
            value = amount_string(end.group(1))
        items[name] = (value, document.citation(row))
    require("daily" in items, "claimed_total_not_readable")
    value = sum((money(v[0]) for v in items.values()), money("0"))
    return {"claimed_sgd": format(value, ".2f"), "method": "sum_of_claimed_line_items",
            "sources": [v[1] for v in items.values()]}


def read_correction(document):
    text = "\n".join(row.text for row in document.rows)
    heading = "\n".join(row.text for row in document.rows[:6])
    corrected = bool(re.search(r"\bcorrected\b", heading, re.I))
    replaces = bool(re.search(r"use\s+this\s+claim\s+instead\s+of|replaces?\s+(?:my|the|an)\s+(?:earlier|previous|original)\s+claim", text, re.I))
    require(corrected == replaces, "unclear_correction_instruction")
    sent = []
    for row in document.rows:
        if re.match(r"Sent\s*:", row.text, re.I):
            match = re.search(r"(\d{1,2}\s+[A-Za-z]+\s+\d{4})", row.text)
            require(match is not None, "submission_date_unreadable")
            sent.append(datetime.strptime(match.group(1), "%d %B %Y").date().isoformat())
    require(len(sent) <= 1, "ambiguous_submission_date")
    replaced_date = None
    if corrected:
        match = re.search(r"instead\s+of\s+the\s+one\s+I\s+sent\s+on\s+(\d{1,2}\s+[A-Za-z]+)", text, re.I)
        require(match is not None and sent, "replacement_date_needed")
        replaced_date = datetime.strptime(match.group(1) + " " + sent[0][:4], "%d %B %Y").date().isoformat()
    return {"explicit_replacement": corrected, "submitted_date": sent[0] if sent else None,
            "replaces_submitted_date": replaced_date}


@dataclass
class ClaimEvidence:
    claim_id: str
    tour_code: str
    documents: dict
    claimed: dict
    guests: dict | None
    amendments: list
    correction: dict
    read_issues: list = field(default_factory=list)

    def facts(self):
        flight = self.documents.get("manifest")
        rooming = self.documents.get("rooming_list")
        complete = all(role in self.documents for role in ["claim", "manifest", "rooming_list", "boarding_pass"])
        return ClaimFacts(
            claim_id=self.claim_id, tour_code=self.tour_code,
            claimed_sgd=self.claimed["claimed_sgd"],
            scheduled_departure=flight.flight["scheduled_departure"] if flight else None,
            flight_source=flight.reference() if flight else None,
            guest_count=self.guests["guest_count"] if self.guests else None,
            guest_source=rooming.reference(self.guests["source"]["page"]) if self.guests and rooming else None,
            supporting_documents_complete=complete, ops_amendments=self.amendments)

    def validate(self, facts):
        """Reject fabricated or cross-document candidate facts, including from an LLM.

        A candidate must match independently registered/extracted evidence. The
        source page and role are part of that comparison; existence is insufficient.
        Replacement links are assigned separately by the deterministic batch check.
        """
        expected = self.facts()
        require(facts.replaced_by is None and facts.replacement_source is None, "unvalidated_replacement_link")
        require(facts.model_dump() == expected.model_dump(), "candidate_not_supported_by_registered_evidence")
        return expected

    def public_summary(self):
        flight = self.documents.get("manifest")
        return {
            "documents": [d.summary() for d in self.documents.values()],
            "claimed_amount_evidence": self.claimed,
            "guest_total_evidence": self.guests,
            "flight_evidence": ({**flight.flight, "source_document": flight.source} if flight else None),
            "correction": self.correction,
            "read_issues": self.read_issues,
        }


def read_claim_folder(folder, references):
    require(not folder.is_symlink(), "claim_folder_symlink_not_allowed")
    require(bool(re.fullmatch(r"C-\d{4}", folder.name)), "invalid_claim_folder")
    paths = sorted(p for p in folder.iterdir() if p.suffix.lower() == ".pdf")
    require(len(paths) <= 12, "too_many_documents")
    documents = {}
    for path in paths:
        document = read_document(path, folder.name)
        require(document.role not in documents, "multiple_documents_of_same_role")
        documents[document.role] = document
    require("claim" in documents, "claim_document_missing")
    claim = documents["claim"]
    tour = tour_from_rows(claim)
    references.lookup_tour(tour)
    for role in ["manifest", "rooming_list"]:
        if role in documents:
            other = documents[role]
            other_tour = other.flight["tour_code"] if role == "manifest" else tour_from_rows(other)
            require(other_tour == tour, "cross_document_tour_conflict")
    guests, issues = None, []
    if "rooming_list" in documents:
        try:
            guests = read_guest_count(documents["rooming_list"])
        except NeedsReview as error:
            issues.append(str(error))
    # Boarding passes establish document presence only in this version. Date,
    # traveller identity and both journey legs still require officer inspection.
    try:
        claimed = read_claimed_amount(claim)
    except NeedsReview as error:
        claimed = {"claimed_sgd": None, "method": "requires_review", "sources": []}
        issues.append(str(error))
    return ClaimEvidence(folder.name, tour, documents, claimed,
                         guests, read_amendments(claim), read_correction(claim), issues)


def identify_failed_claim_tour(folder):
    """Recover only a claim's tour ID when some other supporting PDF failed.

    This is for duplicate screening, never to calculate an unsuccessful claim.
    Unsupported/sensitive PDFs still go through the same protected reader.
    """
    tours = []
    if folder.is_symlink():
        return None
    for path in sorted(folder.glob("*.pdf")):
        try:
            document = read_document(path, folder.name)
            if document.role == "claim":
                tours.append(tour_from_rows(document))
        except Exception:
            continue
    return tours[0] if len(tours) == 1 else None


def resolve_replacements(evidence_by_id):
    """Match an explicit correction's cited earlier sent date within the same tour.

    Conflicting or unlinked duplicates are held; claim-number order is not evidence.
    Returns validated links and per-claim reasons. Never consults a scoring key.
    """
    groups = {}
    for evidence in evidence_by_id.values():
        groups.setdefault(evidence.tour_code, []).append(evidence)
    links, problems = {}, {}
    for group in groups.values():
        if len(group) == 1:
            if group[0].correction["explicit_replacement"]:
                problems[group[0].claim_id] = "earlier_claim_missing_for_correction"
            continue
        corrected = [e for e in group if e.correction["explicit_replacement"]]
        if len(group) != 2 or len(corrected) != 1:
            problems.update({e.claim_id: "unresolved_duplicate_tour_claims" for e in group})
            continue
        newer = corrected[0]
        older = next(e for e in group if e is not newer)
        old_date = older.correction["submitted_date"]
        new_date = newer.correction["submitted_date"]
        if not (old_date and new_date and old_date < new_date
                and old_date == newer.correction["replaces_submitted_date"]):
            problems.update({e.claim_id: "replacement_does_not_match_earlier_submission" for e in group})
            continue
        links[older.claim_id] = (newer.claim_id, newer.documents["claim"].reference())
    return links, problems
