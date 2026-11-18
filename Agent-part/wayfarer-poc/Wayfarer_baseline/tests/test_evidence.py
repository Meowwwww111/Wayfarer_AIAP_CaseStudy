"""Synthetic evidence, privacy and failure cases, independent of the answer key."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pymupdf

from manifest_reader import NeedsReview
from run_baseline import run_batch
from wayfarer_core.calculation import calculate_claim
from wayfarer_core.evidence import (
    RegisteredDocument, Row, read_amendments, read_claimed_amount,
    read_claim_folder, read_document, read_guest_count, resolve_replacements,
)
from test_calculation import ExampleReferences


TOUR = "AS-VNM-2608-A"


def pdf_file(path, lines):
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        for y, text in lines:
            page.insert_text((30, y), text, fontsize=9)
        pdf.save(path)


def example_folder(root, claim_id="C-0001", tour=TOUR, sent=None, corrected=False):
    folder = root / claim_id
    folder.mkdir()
    rows = [(40, "CORRECTED claim" if corrected else "Allowance claim"),
            (60, tour), (80, "Daily allowance 5 days x S$60 = S$300.00"),
            (100, "Total S$300.00")]
    if sent:
        rows.append((120, "Sent: " + sent))
    if corrected:
        rows.append((140, "Please use this claim instead of the one I sent on 21 August."))
    pdf_file(folder / "claim.pdf", rows)
    pdf_file(folder / "rooming.pdf", [(40, "Example Hotel"), (60, "ROOMING LIST"),
                                      (80, tour), (200, "Total 31 guests in 18 rooms")])
    pdf_file(folder / "boarding.pdf", [(40, "Boarding Pass"), (60, "SIN HAN"),
                                       (150, "Boarding Pass"), (170, "HAN SIN")])
    pdf_file(folder / "flight.pdf", [
        (40, "EQUINOX PACIFIC"), (60, "PASSENGER NAME LIST"), (80, "GROUP " + tour),
        (100, "FLIGHT ZQ 100 DATE 03AUG26 STD 0900 SECTOR SIN-HAN"),
        (180, "Passenger SENSITIVE EXAMPLE A1234567B"),
    ])
    return folder


def memory_document(role, lines):
    return RegisteredDocument("C-0001", "example.pdf", role, 1, "synthetic",
                              [Row(text, 1, (20, 20 + i * 15, 500, 30 + i * 15))
                               for i, text in enumerate(lines)])


class EvidenceChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.folder = example_folder(self.root)
        self.refs = ExampleReferences()

    def tearDown(self):
        self.tmp.cleanup()

    def test_sensitive_manifest_body_never_reaches_public_output(self):
        original = pymupdf.Page.get_text

        def bounded_read(page, *args, **kwargs):
            if Path(page.parent.name).name == "flight.pdf":
                clip = kwargs.get("clip")
                self.assertIsNotNone(clip)
                self.assertLessEqual(clip.y1, 118)
            return original(page, *args, **kwargs)

        with patch.object(pymupdf.Page, "get_text", bounded_read):
            evidence = read_claim_folder(self.folder, self.refs)
        manifest = evidence.documents["manifest"]
        self.assertEqual(manifest.rows, [])
        output = json.dumps(evidence.public_summary())
        for forbidden in ["A1234567B", "SENSITIVE EXAMPLE", "Passenger SENSITIVE"]:
            self.assertNotIn(forbidden, output)
        self.assertEqual(evidence.facts().scheduled_departure, "09:00")

    def test_fabricated_values_sources_roles_and_pages_are_rejected(self):
        evidence = read_claim_folder(self.folder, self.refs)
        facts = evidence.facts()
        for changes in [
            {"guest_count": 30}, {"scheduled_departure": "01:00"}, {"claimed_sgd": "999.00"},
            {"guest_source": facts.flight_source},
            {"guest_source": facts.guest_source.model_copy(update={"page": 9})},
            {"flight_source": facts.flight_source.model_copy(update={"document": "C-9999/flight.pdf"})},
            {"supporting_documents_complete": False}, {"replaced_by": "C-0002"},
        ]:
            with self.subTest(changes=list(changes)), self.assertRaises(NeedsReview):
                evidence.validate(facts.model_copy(update=changes))

    def test_guest_total_comes_from_hotel_not_manifest(self):
        result = read_claim_folder(self.folder, self.refs)
        self.assertEqual(result.facts().guest_count, 31)
        self.assertEqual(result.facts().guest_source.document, "C-0001/rooming.pdf")
        self.assertEqual(calculate_claim(result.facts(), self.refs)["calculated_sgd"], "400.00")

    def test_missing_boarding_pass_holds_amount_but_retains_daily(self):
        (self.folder / "boarding.pdf").unlink()
        facts = read_claim_folder(self.folder, self.refs).facts()
        result = calculate_claim(facts, self.refs)
        self.assertEqual(result["status"], "needs_information")
        self.assertIsNone(result["calculated_sgd"])
        self.assertEqual(result["daily_allowance_sgd"], "300.00")

    def test_missing_guest_total_is_unknown_not_zero(self):
        (self.folder / "rooming.pdf").unlink()
        pdf_file(self.folder / "rooming.pdf", [(40, "Example Hotel"), (60, "ROOMING LIST"), (80, TOUR),
                                              (200, "Rooms: 18")])
        evidence = read_claim_folder(self.folder, self.refs)
        result = calculate_claim(evidence.facts(), self.refs)
        self.assertIsNone(result["large_group_sgd"])
        self.assertIsNone(result["calculated_sgd"])

    def test_conflicting_tour_codes_block_calculation(self):
        (self.folder / "rooming.pdf").unlink()
        pdf_file(self.folder / "rooming.pdf", [(40, "Example Hotel"), (60, "ROOMING LIST"),
                                              (80, "AS-JPN-2608-A"), (200, "Total 31 guests in 18 rooms")])
        with self.assertRaisesRegex(NeedsReview, "cross_document_tour_conflict"):
            read_claim_folder(self.folder, self.refs)

    def test_unknown_manifest_and_sensitive_nonmanifest_are_blocked(self):
        for lines, reason in [
            ([(40, "NEW AIRLINE MANIFEST"), (180, "Passenger A1234567B")], "unrecognised_manifest_layout"),
            ([(40, "Allowance claim"), (180, "A1234567B")], "unexpected_sensitive_content"),
        ]:
            path = self.root / "unknown.pdf"
            path.unlink(missing_ok=True)
            pdf_file(path, lines)
            with self.subTest(reason=reason), self.assertRaisesRegex(NeedsReview, reason):
                read_document(path, "C-0001")

    def test_unexplained_duplicate_claims_are_held(self):
        other = example_folder(self.root, "C-0002")
        evidence = {f.name: read_claim_folder(f, self.refs) for f in [self.folder, other]}
        links, problems = resolve_replacements(evidence)
        self.assertEqual(links, {})
        self.assertEqual(set(problems), {"C-0001", "C-0002"})

    def test_correction_uses_matching_earlier_date_not_claim_number(self):
        # Deliberately use descending claim IDs, making ID-order shortcuts fail.
        self.folder.rename(self.root / "unused")
        old = example_folder(self.root, "C-0009", sent="Friday, 21 August 2026 10:00 AM")
        new = example_folder(self.root, "C-0002", sent="Tuesday, 25 August 2026 10:00 AM", corrected=True)
        evidence = {f.name: read_claim_folder(f, self.refs) for f in [old, new]}
        links, problems = resolve_replacements(evidence)
        self.assertEqual(problems, {})
        self.assertEqual(links["C-0009"][0], "C-0002")
        evidence["C-0009"].correction["submitted_date"] = "2026-08-20"
        links, problems = resolve_replacements(evidence)
        self.assertEqual(links, {})
        self.assertEqual(len(problems), 2)

    def test_failed_known_tour_does_not_block_unrelated_claim(self):
        other = example_folder(self.root, "C-0002", tour="AS-JPN-2608-A")
        pdf_file(self.folder / "unexpected.pdf", [(40, "Unknown document")])
        claims = self.root / "claims"
        claims.mkdir()
        self.folder.rename(claims / self.folder.name)
        other.rename(claims / other.name)
        with patch("run_baseline.ReferenceStore", return_value=self.refs):
            report = run_batch(self.root)
        rows = {r["claim_id"]: r for r in report["results"]}
        self.assertEqual(rows["C-0001"]["status"], "needs_manual_review")
        self.assertEqual(rows["C-0002"]["status"], "ready_for_review")
        self.assertEqual(rows["C-0002"]["calculated_sgd"], "400.00")

    def test_symlink_cannot_supply_cross_folder_evidence(self):
        target = self.folder / "rooming.pdf"
        path = self.root / "external.pdf"
        path.symlink_to(target)
        with self.assertRaisesRegex(NeedsReview, "document_symlink_not_allowed"):
            read_document(path, "C-9999")


class ParsingChecks(unittest.TestCase):
    def test_claim_line_items_are_summed_when_no_total(self):
        doc = memory_document("claim", ["Claim", "Daily allowance: 5 days x S$60 = S$300.00",
                                         "Post-midnight departure, ZQ 100 at 0100 hrs: 60.00", "Large group: n/a (20 pax)"])
        result = read_claimed_amount(doc)
        self.assertEqual(result["claimed_sgd"], "360.00")
        self.assertEqual(result["method"], "sum_of_claimed_line_items")

    def test_ops_override_values_do_not_include_old_total(self):
        doc = memory_document("claim", ["Daily allowance 8 days x S$100 [amended by Ops, was S$85] S$800.00",
                                         "Total [amended by Ops, was S$740.00] S$860.00"])
        changes = read_amendments(doc)
        self.assertEqual([(a.field, a.old_value, a.new_value) for a in changes],
                         [("daily_rate", "85.00", "100.00"), ("total", "740.00", "860.00")])
        self.assertEqual(read_claimed_amount(doc)["claimed_sgd"], "860.00")

    def test_ambiguous_totals_and_ops_notes_are_held(self):
        for lines, reader in [(["Total S$300", "Total S$400"], read_claimed_amount),
                              (["Rate S$75 amended by Ops"], read_amendments),
                              (["Total 30 guests in 18 rooms", "Total 31 guests in 18 rooms"], read_guest_count)]:
            with self.subTest(reader=reader.__name__), self.assertRaises(NeedsReview):
                reader(memory_document("rooming_list" if reader == read_guest_count else "claim", lines))

    def test_pdf_money_is_not_partially_parsed_or_silently_rounded(self):
        for value in ["S$75.001", "S$1,2,3", "-75.00"]:
            with self.subTest(value=value), self.assertRaises(NeedsReview):
                read_claimed_amount(memory_document("claim", ["Total " + value]))

    def test_guest_reader_rejects_other_roles_and_room_counts(self):
        for role, lines in [("manifest", ["Total 31 guests, 18 rooms"]),
                            ("rooming_list", ["Total 31 rooms", "PAX 2"])]:
            with self.subTest(role=role), self.assertRaises(NeedsReview):
                read_guest_count(memory_document(role, lines))


if __name__ == "__main__":
    unittest.main()
