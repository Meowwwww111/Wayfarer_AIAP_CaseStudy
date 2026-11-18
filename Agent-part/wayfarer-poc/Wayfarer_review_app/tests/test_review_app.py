"""Evidence boundaries and stale results are financial-review behaviours, not CSS checks."""

import copy
import hashlib
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from review_data import ReviewStore, ViewError, choose_report
from serve_reviews import handler_for


def pdf_file(path, lines):
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        for y, text in lines:
            page.insert_text((30, y), text, fontsize=9)
        pdf.save(path)


class ReviewAppChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data = self.root / "development/data-pack"
        self.claim = self.data / "claims/C-0901"
        self.claim.mkdir(parents=True)
        (self.root / "outputs").mkdir()
        pdf_file(self.claim / "flight.pdf", [(40, "EQUINOX PACIFIC"), (60, "PASSENGER NAME LIST"),
                                             (80, "GROUP AS-VNM-2608-A"),
                                             (100, "FLIGHT ZQ 100 DATE 03AUG26 STD 0900 SECTOR SIN-HAN"),
                                             (180, "Passenger SENSITIVE EXAMPLE A1234567B")])
        pdf_file(self.claim / "rooming.pdf", [(40, "Example Hotel"), (60, "ROOMING LIST"), (80, "AS-VNM-2608-A"),
                                              (150, "Private Guest Name"), (200, "Total 31 guests in 18 rooms")])
        pdf_file(self.claim / "claim.pdf", [(40, "Allowance claim"), (60, "AS-VNM-2608-A"), (100, "Total S$300.00")])
        pdf_file(self.claim / "boarding.pdf", [(40, "BOARDING PASS"), (60, "SIN HAN"), (150, "BOARDING PASS"), (170, "HAN SIN")])
        assignment = self.data / "tour_assignments.csv"
        assignment.write_text("tour_code,tour_name,tour_leader_name\nAS-VNM-2608-A,Example tour 5D4N,Example Leader\n")
        documents = [{"document": "C-0901/" + name, "role": role, "pages": 1,
                      "sha256": hashlib.sha256((self.claim / name).read_bytes()).hexdigest()}
                     for name, role in [("flight.pdf", "manifest"), ("rooming.pdf", "rooming_list"),
                                        ("claim.pdf", "claim"), ("boarding.pdf", "boarding_pass")]]
        self.report = {"batch_id": "synthetic-batch", "dataset": "development", "api_key": "never-export-this",
                       "reference_versions": {"tour_assignments.csv": hashlib.sha256(assignment.read_bytes()).hexdigest()},
                       "results": [{"claim_id": "C-0901", "tour_code": "AS-VNM-2608-A", "approach": "agent", "repeat": 1,
                                    "status": "ready_for_review", "calculated_sgd": "400.00", "claimed_sgd": "300.00",
                                    "guest_count": 31, "payment_approved": False, "evidence": {"documents": documents},
                                    "flags": [], "complete_review_pass": None}]}
        self.report_path = self.root / "outputs/comparison_latest.json"
        self.save_report()
        self.store = ReviewStore(self.root, self.data, self.report_path)

    def tearDown(self):
        self.tmp.cleanup()

    def save_report(self):
        self.report_path.write_text(json.dumps(self.report), encoding="utf-8")

    def preview(self, role):
        view = self.store.public()
        return self.store.preview(view["report_id"], "r0", role)

    def test_projection_preserves_amounts_and_does_not_export_arbitrary_metadata(self):
        view = self.store.public()
        self.assertEqual(view["rows"][0]["calculated_sgd"], "400.00")
        self.assertEqual(view["rows"][0]["leader_name"], "Example Leader")
        self.assertEqual(view["rows"][0]["freshness"], "unchanged")
        self.assertIsNone(view["rows"][0]["complete_review_pass"])
        self.assertNotIn("never-export-this", json.dumps(view))

    def test_manifest_preview_reads_only_the_heading_and_returns_a_raster_excerpt(self):
        original = pymupdf.Page.get_text
        from unittest.mock import patch

        def bounded(page, *args, **kwargs):
            if Path(page.parent.name).name == "flight.pdf":
                self.assertIsNotNone(kwargs.get("clip"))
                self.assertLessEqual(kwargs["clip"].y1, 118)
            return original(page, *args, **kwargs)

        with patch.object(pymupdf.Page, "get_text", bounded):
            result = self.preview("manifest")
        self.assertEqual(result["facts"]["scheduled_departure"], "09:00")
        self.assertEqual(len(result["images"]), 1)
        self.assertTrue(result["images"][0]["data_url"].startswith("data:image/png;base64,"))
        self.assertNotIn("A1234567B", json.dumps(result))
        self.assertNotIn("SENSITIVE EXAMPLE", json.dumps(result))

    def test_rooming_preview_is_the_total_not_the_guest_table(self):
        result = self.preview("rooming_list")
        self.assertEqual(result["facts"]["guest_count"], 31)
        self.assertEqual(len(result["images"]), 1)
        self.assertNotIn("Private Guest Name", json.dumps(result))

    def test_document_change_marks_the_review_stale_and_blocks_preview(self):
        path = self.claim / "claim.pdf"
        path.write_bytes(path.read_bytes() + b"changed")
        view = self.store.public()
        self.assertEqual(view["rows"][0]["display_status"], "needs_fresh_review")
        self.assertEqual(view["rows"][0]["calculated_sgd"], "400.00")  # Saved history is retained.
        with self.assertRaisesRegex(ViewError, "Sources changed"):
            self.preview("manifest")

    def test_changed_reference_marks_all_affected_results_stale(self):
        with (self.data / "tour_assignments.csv").open("a") as stream:
            stream.write("changed")
        self.assertEqual(self.store.public()["rows"][0]["display_status"], "needs_fresh_review")

    def test_wrong_role_and_cross_claim_paths_are_denied(self):
        self.report["results"][0]["evidence"]["documents"][0]["role"] = "claim"
        self.report["results"][0]["evidence"]["documents"][2]["role"] = "manifest"
        self.save_report()
        with self.assertRaisesRegex(ViewError, "role does not match"):
            self.preview("claim")
        self.report["results"][0]["evidence"]["documents"][0]["document"] = "../outside.pdf"
        self.save_report()
        with self.assertRaisesRegex(ViewError, "outside"):
            self.store.public()

    def test_unknown_sensitive_and_approved_content_are_blocked(self):
        self.report["results"][0]["flags"] = [{"code": "A1234567B"}]
        self.save_report()
        with self.assertRaisesRegex(ViewError, "sensitive-data review"):
            self.store.public()
        self.report["results"][0]["flags"] = []
        self.report["results"][0]["payment_approved"] = True
        self.save_report()
        with self.assertRaisesRegex(ViewError, "payment approval records"):
            self.store.public()

    def test_old_report_token_and_unavailable_role_are_denied(self):
        with self.assertRaisesRegex(ViewError, "report changed"):
            self.store.preview("old-token", "r0", "manifest")
        view = self.store.public()
        with self.assertRaisesRegex(ViewError, "not available"):
            self.store.preview(view["report_id"], "r0", "passport")

    def test_auto_selection_does_not_use_a_fixed_copy_of_an_older_run(self):
        fixed = self.root / "outputs/comparison_latest_review_fixed.json"
        data = copy.deepcopy(self.report)
        data["presentation_fix"] = {"source_report_sha256": hashlib.sha256(self.report_path.read_bytes()).hexdigest()}
        fixed.write_text(json.dumps(data))
        self.assertEqual(choose_report(self.root), fixed)
        self.report["batch_id"] = "newer-run"
        self.save_report()
        self.assertEqual(choose_report(self.root), self.report_path)

    def test_missing_source_retains_saved_review_but_blocks_current_preview(self):
        (self.claim / "rooming.pdf").unlink()
        row = self.store.public()["rows"][0]
        self.assertEqual(row["freshness"], "unavailable")
        self.assertEqual(row["calculated_sgd"], "400.00")
        with self.assertRaises(ViewError):
            self.preview("claim")

    def test_http_routes_do_not_expose_pdfs_directories_or_write_actions(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(self.store))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        base = "http://127.0.0.1:" + str(server.server_port)
        try:
            result = json.load(opener.open(base + "/api/reviews"))
            self.assertEqual(len(result["rows"]), 1)
            for path, method, status in [("/development/data-pack/claims/C-0901/flight.pdf", "GET", 404),
                                         ("/../.env", "GET", 404), ("/api/reviews", "POST", 405)]:
                with self.subTest(path=path), self.assertRaises(urllib.error.HTTPError) as error:
                    opener.open(urllib.request.Request(base + path, method=method))
                self.assertEqual(error.exception.code, status)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=1)


if __name__ == "__main__":
    unittest.main()
