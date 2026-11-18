"""Focused checks of field parsing and review behaviour using made-up PDFs."""

import tempfile
import unittest
from pathlib import Path

import pymupdf as fitz

from manifest_reader import NeedsReview, clock_24, extract_flight_details, one_match, process_claim


class ManifestReaderChecks(unittest.TestCase):
    def test_clock_boundaries_and_am_pm(self):
        for source, expected in [("12:00 AM", "00:00"), ("12:15 PM", "12:15"),
                                 ("05.59", "05:59"), ("0600", "06:00")]:
            with self.subTest(source=source):
                self.assertEqual(clock_24(source), expected)

    def test_actual_departure_is_not_used_for_a_missing_scheduled_time(self):
        lines = [{"text": "ATD 0040", "bbox": [1, 1, 10, 10]}]
        with self.assertRaises(NeedsReview):
            one_match(lines, r"\bSTD\s+(\d{4})\b")

    def test_ambiguous_field_needs_review(self):
        lines = [{"text": "STD 2355 STD 0040", "bbox": [1, 1, 10, 10]}]
        with self.assertRaises(NeedsReview):
            one_match(lines, r"\bSTD\s+(\d{4})\b")

    def test_unknown_layout_has_no_model_facing_pdf_text(self):
        with tempfile.TemporaryDirectory() as folder:
            claim = Path(folder) / "C-0001"
            claim.mkdir()
            pdf = fitz.open()
            page = pdf.new_page()
            page.insert_text((40, 40), "Unfamiliar airline manifest")
            page.insert_text((40, 80), "Passenger details would be here")
            pdf.save(claim / "manifest.pdf")
            pdf.close()
            self.assertEqual(process_claim(claim), {
                "claim_id": "C-0001", "status": "needs_manual_review",
                "reason": "manifest_missing_unrecognised_or_multiple",
            })

    def test_known_airline_with_incomplete_heading_needs_review(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "manifest.pdf"
            pdf = fitz.open()
            page = pdf.new_page()
            page.insert_text((40, 40), "EQUINOX PACIFIC")
            page.insert_text((40, 60), "PASSENGER NAME LIST")
            pdf.save(path)
            pdf.close()
            with self.assertRaises(NeedsReview):
                extract_flight_details(path)


if __name__ == "__main__":
    unittest.main()
