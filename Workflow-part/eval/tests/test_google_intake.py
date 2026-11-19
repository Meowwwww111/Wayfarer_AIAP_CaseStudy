"""Offline contract tests: real connector over HTTPX synthetic Google responses."""
from copy import deepcopy
import base64
import json
import unittest
from importlib.util import find_spec
from urllib.parse import parse_qs
from unittest.mock import patch

import httpx


ENV = {
    "GMAIL_CLIENT_ID": "1234567890-synthetic.apps.googleusercontent.com",
    "GMAIL_CLIENT_SECRET": "SYNTHETIC_CLIENT_SECRET",
    "GMAIL_REFRESH_TOKEN": "SYNTHETIC_GMAIL_TOKEN",
    "GMAIL_SCOPES": "https://www.googleapis.com/auth/gmail.readonly",
    "GMAIL_INTAKE_QUERY": 'subject:"Wayfarer demo" has:attachment',
    "GMAIL_ACCOUNT_EMAIL": "demo@example.test",
    "DRIVE_REFRESH_TOKEN": "SYNTHETIC_DRIVE_TOKEN",
    "DRIVE_SCOPES": "https://www.googleapis.com/auth/drive.readonly",
    "DRIVE_FOLDER_ID": "synthetic_folder_123456",
    "DRIVE_ACCOUNT_EMAIL": "demo@example.test",
}
FOLDER = {"id": "claim_folder", "name": "C-0902", "mimeType": "application/vnd.google-apps.folder", "trashed": False}
PDF = {"id": "claim_pdf", "name": "C-0902-claim.pdf", "mimeType": "application/pdf", "size": "8", "version": "1", "modifiedTime": "2026-01-01T00:00:00Z", "parents": ["claim_folder"], "trashed": False}
MESSAGE = {"id": "message_123", "internalDate": "1234567890", "payload": {"headers": [{"name": "Subject", "value": "Wayfarer demo C-0903"}], "mimeType": "multipart/mixed", "parts": [{"partId": "1", "filename": "C-0903.pdf", "mimeType": "application/pdf", "body": {"attachmentId": "attachment_123", "size": 8}}]}}


class GoogleIntakeTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(find_spec("poc.wayfarer_intake"), "Google intake package is missing")
        from poc.wayfarer_intake import google
        self.google = google
        self.calls = []
        self.env = dict(ENV)
        self.override = None

    def respond(self, request):
        self.calls.append(request)
        if self.override:
            response = self.override(request)
            if response is not None:
                return response
        path = request.url.path
        if request.url.host == "oauth2.googleapis.com":
            token = parse_qs(request.content.decode())["refresh_token"][0]
            source = "drive" if "DRIVE" in token else "gmail"
            return httpx.Response(200, json={"access_token": "SYNTHETIC_ACCESS_" + source, "expires_in": 3600, "token_type": "Bearer", "scope": self.env[source.upper() + "_SCOPES"]})
        if path.endswith("/about"):
            return httpx.Response(200, json={"user": {"emailAddress": ENV["DRIVE_ACCOUNT_EMAIL"]}})
        if path.endswith("/profile"):
            return httpx.Response(200, json={"emailAddress": ENV["GMAIL_ACCOUNT_EMAIL"]})
        if path.endswith("/files/" + ENV["DRIVE_FOLDER_ID"]):
            return httpx.Response(200, json={"id": ENV["DRIVE_FOLDER_ID"], "mimeType": "application/vnd.google-apps.folder", "trashed": False})
        if path.endswith("/files"):
            files = [PDF] if "claim_folder" in request.url.params.get("q", "") else [FOLDER]
            return httpx.Response(200, json={"files": files})
        if path.endswith("/files/claim_pdf"):
            return httpx.Response(200, content=b"%PDFdemo") if request.url.params.get("alt") == "media" else httpx.Response(200, json=PDF)
        if path.endswith("/messages"):
            return httpx.Response(200, json={"messages": [{"id": MESSAGE["id"]}]})
        if path.endswith("/messages/" + MESSAGE["id"]):
            return httpx.Response(200, json=MESSAGE)
        if path.endswith("/attachments/attachment_123"):
            return httpx.Response(200, json={"size": 8, "data": base64.urlsafe_b64encode(b"%PDFdemo").decode().rstrip("=")})
        self.fail("Unexpected synthetic Google request")

    def sources(self):
        client = httpx.Client(transport=httpx.MockTransport(self.respond), trust_env=False)
        self.addCleanup(client.close)
        result = self.google.GoogleSources(self.env, client=client)
        self.addCleanup(result.close)
        return result

    def test_flexible_email_subjects_resolve_attachment_id(self):
        for subject in (
            'claims-Rozario',
            'Rozario-claims',
            'Travel allowance submission',
            'Claim Submission – Rozario',
            'Rozario – Travel Allowance',
            'Travel Claim – C-0903',
            'November Travel Claim – Rozario',
        ):
            with self.subTest(subject=subject):
                message = deepcopy(MESSAGE)
                message['payload']['headers'][0]['value'] = subject
                self.override = lambda request: httpx.Response(200, json=message) if request.url.path.endswith('/messages/' + MESSAGE['id']) else None
                source = self.sources()
                item = next(item for item in source.discover() if item.source == 'gmail')
                self.assertEqual(item.claim_id, 'C-0903')
                self.assertEqual(source.download(item), {'C-0903.pdf': b'%PDFdemo'})

    def test_rotating_gmail_attachment_tokens_do_not_change_submission(self):
        reads = 0
        def respond(request):
            nonlocal reads
            if request.url.path.endswith('/messages/' + MESSAGE['id']):
                reads += 1
                message = deepcopy(MESSAGE)
                message['payload']['parts'][0]['body']['attachmentId'] = f'token_{reads}'
                return httpx.Response(200, json=message)
            if '/attachments/token_' in request.url.path:
                self.assertTrue(request.url.path.endswith(f'/token_{reads}'))
                return httpx.Response(200, json={'size': 8, 'data': base64.urlsafe_b64encode(b'%PDFdemo').decode()})
        self.override = respond
        source = self.sources()
        first = next(x for x in source.discover() if x.source == 'gmail')
        second = next(x for x in source.discover() if x.source == 'gmail')
        self.assertEqual(first.version, second.version)
        self.assertEqual(source.download(first), {'C-0903.pdf': b'%PDFdemo'})

    def test_changed_gmail_attachment_metadata_still_blocks_download(self):
        for field, value in (('filename', 'different.pdf'), ('mimeType', 'application/zip'), ('partId', '2'), ('size', 9)):
            with self.subTest(field=field):
                self.override = None
                source = self.sources()
                item = next(x for x in source.discover() if x.source == 'gmail')
                message = deepcopy(MESSAGE)
                part = message['payload']['parts'][0]
                (part['body'] if field == 'size' else part)[field] = value
                self.override = lambda request: httpx.Response(200, json=message) if request.url.path.endswith('/messages/' + MESSAGE['id']) else None
                with self.assertRaises(self.google.GoogleError) as caught:
                    source.download(item)
                self.assertEqual(caught.exception.code, 'SOURCE_CHANGED')

    def test_email_without_id_reaches_document_identification(self):
        message = deepcopy(MESSAGE)
        message['payload']['headers'][0]['value'] = 'Rozario-claims'
        message['payload']['parts'][0]['filename'] = 'claim.pdf'
        self.override = lambda request: httpx.Response(200, json=message) if request.url.path.endswith('/messages/' + MESSAGE['id']) else None
        source = self.sources()
        item = next(item for item in source.discover() if item.source == 'gmail')
        self.assertEqual(item.claim_id, '')
        self.assertIsNone(item.error)
        self.assertEqual(source.download(item), {'claim.pdf': b'%PDFdemo'})

    def test_unconfigured_sources_make_no_requests(self):
        self.env = {}
        sources = self.sources()
        self.assertEqual(sources.discover(), [])
        self.assertEqual([item["configured"] for item in sources.status()], [False, False])
        self.assertEqual(self.calls, [])

    def test_metadata_readiness_is_safe_and_uses_separate_refresh_tokens(self):
        statuses = self.sources().status()
        self.assertEqual({item["state"] for item in statuses}, {"ready"})
        self.assertEqual({item["source"] for item in statuses}, {"drive", "gmail"})
        self.assertNotIn("demo@example.test", json.dumps(statuses))
        refresh = [parse_qs(request.content.decode()) for request in self.calls if request.method == "POST"]
        self.assertEqual({item["refresh_token"][0] for item in refresh}, {ENV["DRIVE_REFRESH_TOKEN"], ENV["GMAIL_REFRESH_TOKEN"]})
        self.assertEqual({item["client_id"][0] for item in refresh}, {ENV["GMAIL_CLIENT_ID"]})

    def test_discover_and_download_drive_folder_and_gmail_attachment(self):
        sources = self.sources()
        found = sources.discover()
        self.assertEqual({item.claim_id for item in found}, {"C-0902", "C-0903"})
        for item in found:
            self.assertEqual(item.state, "discovered")
            self.assertEqual(sources.download(item), {item.files[0].name: b"%PDFdemo"})
        for request in self.calls:
            self.assertIn(request.method, {"GET", "POST"})
            if request.method == "POST":
                self.assertEqual(request.url.host, "oauth2.googleapis.com")
        gmail_lists = [request for request in self.calls if request.url.path.endswith("/messages")]
        self.assertEqual(gmail_lists[0].url.params["q"], ENV["GMAIL_INTAKE_QUERY"])

    def test_missing_gmail_query_does_not_block_drive_or_read_mail(self):
        self.env.pop("GMAIL_INTAKE_QUERY")
        sources = self.sources()
        self.assertEqual([item.claim_id for item in sources.discover()], ["C-0902"])
        self.assertEqual(sources.errors["gmail"], "GMAIL_QUERY_REQUIRED")
        self.assertFalse(any(request.url.host == "gmail.googleapis.com" for request in self.calls))

    def test_broad_gmail_query_is_rejected(self):
        self.env["GMAIL_INTAKE_QUERY"] = "has:attachment"
        sources = self.sources()
        sources.discover()
        self.assertEqual(sources.errors["gmail"], "GMAIL_QUERY_REQUIRED")

    def test_revoked_gmail_token_is_sanitized_and_drive_still_discovers(self):
        def override(request):
            if request.method == "POST" and b"GMAIL_TOKEN" in request.content:
                return httpx.Response(400, json={"error": "invalid_grant", "secret": "PRIVATE_ERROR_SENTINEL"})
        self.override = override
        sources = self.sources()
        self.assertEqual([item.claim_id for item in sources.discover()], ["C-0902"])
        self.assertEqual(sources.errors, {"gmail": "AUTH_REQUIRED"})
        self.assertNotIn("PRIVATE_ERROR_SENTINEL", repr(sources.errors))
        self.assertEqual(len([request for request in self.calls if request.method == "POST" and b"GMAIL_TOKEN" in request.content]), 1)

    def test_wrong_drive_account_blocks_listing(self):
        self.override = lambda request: httpx.Response(200, json={"user": {"emailAddress": "other@example.test"}}) if request.url.path.endswith("/about") else None
        sources = self.sources()
        self.assertEqual([item.claim_id for item in sources.discover()], ["C-0903"])
        self.assertEqual(sources.errors["drive"], "ACCOUNT_MISMATCH")
        self.assertFalse(any(request.url.path.endswith("/files") for request in self.calls))

    def test_unknown_file_type_for_known_claim_is_visible(self):
        self.override = lambda request: httpx.Response(200, json={"files": [{**PDF, "name": "C-0902.xlsx", "mimeType": "application/octet-stream"}]}) if request.url.path.endswith("/files") and "claim_folder" in request.url.params.get("q", "") else None
        item = next(item for item in self.sources().discover() if item.source == "drive")
        self.assertEqual((item.state, item.error), ("unsupported", "UNSUPPORTED_FILE_TYPE"))

    def test_redirect_is_not_followed_or_exposed(self):
        self.override = lambda request: httpx.Response(302, headers={"Location": "https://private.invalid/secret"}) if request.url.path.endswith("/about") else None
        sources = self.sources()
        sources.discover()
        self.assertEqual(sources.errors["drive"], "UNEXPECTED_REDIRECT")
        self.assertFalse(any(request.url.host == "private.invalid" for request in self.calls))

    def test_pagination_is_bounded_and_repeated_cursor_rejected(self):
        self.override = lambda request: httpx.Response(200, json={"files": [], "nextPageToken": "same_cursor"}) if request.url.path.endswith("/files") else None
        sources = self.sources()
        sources.discover()
        self.assertEqual(sources.errors["drive"], "PAGINATION_LIMIT")
        self.assertLessEqual(len([request for request in self.calls if request.url.path.endswith("/files")]), 3)

    def test_changed_drive_document_is_not_downloaded(self):
        sources = self.sources()
        item = next(item for item in sources.discover() if item.source == "drive")
        self.override = lambda request: httpx.Response(200, json={**PDF, "version": "2"}) if request.url.path.endswith("/files/claim_pdf") and request.url.params.get("alt") != "media" else None
        with self.assertRaises(self.google.GoogleError) as caught:
            sources.download(item)
        self.assertEqual(caught.exception.code, "SOURCE_CHANGED")
        self.assertFalse(any(request.url.params.get("alt") == "media" for request in self.calls))

    def test_large_declared_file_is_quarantined_without_download(self):
        self.override = lambda request: httpx.Response(200, json={"files": [{**PDF, "size": str(21 * 1024 * 1024)}]}) if request.url.path.endswith("/files") and "claim_folder" in request.url.params.get("q", "") else None
        item = next(item for item in self.sources().discover() if item.source == "drive")
        self.assertEqual(item.error, "FILE_TOO_LARGE")

    def test_safe_download_names_reject_path_traversal(self):
        self.override = lambda request: httpx.Response(200, json={"files": [{**PDF, "name": "../C-0902.pdf"}]}) if request.url.path.endswith("/files") and "claim_folder" in request.url.params.get("q", "") else None
        sources = self.sources()
        found = sources.discover()
        self.assertTrue(any(item.error == "UNSAFE_FILENAME" for item in found) or sources.errors.get("drive") == "UNSAFE_FILENAME")

    def test_inline_named_gmail_attachment_is_supported(self):
        message = json.loads(json.dumps(MESSAGE))
        message["payload"]["parts"][0]["body"] = {"size": 8, "data": base64.urlsafe_b64encode(b"%PDFdemo").decode()}
        self.override = lambda request: httpx.Response(200, json=message) if request.url.path.endswith("/messages/" + MESSAGE["id"]) else None
        sources = self.sources()
        item = next(item for item in sources.discover() if item.source == "gmail")
        self.assertEqual(sources.download(item), {"C-0903.pdf": b"%PDFdemo"})

    def test_malformed_token_type_is_a_safe_coded_error(self):
        self.override = lambda request: httpx.Response(200, json={"access_token": "SYNTHETIC_ACCESS", "expires_in": 3600, "token_type": {"private": "SECRET"}}) if request.method == "POST" else None
        sources = self.sources()
        self.assertEqual(sources.discover(), [])
        self.assertEqual(sources.errors, {"drive": "INVALID_RESPONSE", "gmail": "INVALID_RESPONSE"})

    def test_added_drive_folder_document_invalidates_discovered_snapshot(self):
        sources = self.sources()
        item = next(item for item in sources.discover() if item.source == "drive")
        self.override = lambda request: httpx.Response(200, json={"files": [PDF, {**PDF, "id": "extra_pdf", "name": "receipt.pdf"}]}) if request.url.path.endswith("/files") and "claim_folder" in request.url.params.get("q", "") else None
        with self.assertRaises(self.google.GoogleError) as caught:
            sources.download(item)
        self.assertEqual(caught.exception.code, "SOURCE_CHANGED")
        self.assertFalse(any(request.url.params.get("alt") == "media" for request in self.calls))

    def test_google_native_document_with_pdf_name_is_unsupported(self):
        self.override = lambda request: httpx.Response(200, json={"files": [{**PDF, "mimeType": "application/vnd.google-apps.document"}]}) if request.url.path.endswith("/files") and "claim_folder" in request.url.params.get("q", "") else None
        item = next(item for item in self.sources().discover() if item.source == "drive")
        self.assertEqual(item.error, "UNSUPPORTED_FILE_TYPE")

    def test_invalid_gmail_attachment_keeps_known_claim_id(self):
        message = json.loads(json.dumps(MESSAGE))
        message["payload"]["parts"][0]["filename"] = "../C-0903.pdf"
        self.override = lambda request: httpx.Response(200, json=message) if request.url.path.endswith("/messages/" + MESSAGE["id"]) else None
        item = next(item for item in self.sources().discover() if item.source == "gmail")
        self.assertEqual((item.claim_id, item.error), ("C-0903", "UNSAFE_FILENAME"))

    def test_rate_limit_is_not_retried(self):
        self.override = lambda request: httpx.Response(429, json={"private": "secret"}) if request.url.path.endswith("/about") else None
        sources = self.sources()
        sources.discover()
        self.assertEqual(sources.errors["drive"], "RATE_LIMITED")
        self.assertEqual(len([request for request in self.calls if request.url.path.endswith("/about")]), 1)

    def test_network_error_is_sanitized(self):
        def override(request):
            if request.url.path.endswith("/about"):
                raise httpx.ReadTimeout("PRIVATE_FAILURE_CONTENT")
        self.override = override
        sources = self.sources()
        sources.discover()
        self.assertEqual(sources.errors["drive"], "NETWORK_ERROR")

    def test_download_is_bounded_even_when_content_length_is_absent(self):
        sources = self.sources()
        item = next(item for item in sources.discover() if item.source == "drive")
        self.override = lambda request: httpx.Response(200, content=b"x" * 9, headers={"Content-Length": "8"}) if request.url.params.get("alt") == "media" else None
        with patch.object(self.google, "MAX_FILE_BYTES", 8):
            with self.assertRaises(self.google.GoogleError) as caught:
                sources.download(item)
        self.assertEqual(caught.exception.code, "RESPONSE_TOO_LARGE")

    def test_gmail_declared_attachment_size_must_match_downloaded_bytes(self):
        sources = self.sources()
        item = next(item for item in sources.discover() if item.source == "gmail")
        self.override = lambda request: httpx.Response(200, json={"size": 8, "data": base64.urlsafe_b64encode(b"short").decode()}) if "/attachments/" in request.url.path else None
        with self.assertRaises(self.google.GoogleError) as caught:
            sources.download(item)
        self.assertEqual(caught.exception.code, "SOURCE_CHANGED")

    def test_incomplete_explicit_drive_client_does_not_reuse_gmail_secret(self):
        self.env["DRIVE_CLIENT_ID"] = ENV["GMAIL_CLIENT_ID"]
        sources = self.sources()
        self.assertEqual([item.source for item in sources.discover()], ["gmail"])
        self.assertEqual(sources.errors["drive"], "INVALID_CONFIGURATION")

    def test_empty_filtered_gmail_listing_204_means_no_arrivals(self):
        self.override = lambda request: httpx.Response(204) if request.url.path.endswith("/messages") else None
        sources = self.sources()
        self.assertEqual([item.claim_id for item in sources.discover()], ["C-0902"])
        self.assertEqual(sources.errors, {})

    def test_long_opaque_gmail_attachment_token_can_be_downloaded(self):
        message = json.loads(json.dumps(MESSAGE))
        message["payload"]["parts"][0]["body"]["attachmentId"] = "SYNTHETIC_LONG_" + "a" * 600
        def override(request):
            if request.url.path.endswith("/messages/" + MESSAGE["id"]):
                return httpx.Response(200, json=message)
            if "/attachments/" in request.url.path:
                return httpx.Response(200, json={"size": 8, "data": base64.urlsafe_b64encode(b"%PDFdemo").decode()})
        self.override = override
        sources = self.sources()
        item = next(item for item in sources.discover() if item.source == "gmail")
        self.assertEqual(item.state, "discovered")
        self.assertEqual(sources.download(item), {"C-0903.pdf": b"%PDFdemo"})

    def test_oversized_gmail_attachment_token_is_rejected_safely(self):
        message = json.loads(json.dumps(MESSAGE))
        message["payload"]["parts"][0]["body"]["attachmentId"] = "a" * 4097
        self.override = lambda request: httpx.Response(200, json=message) if request.url.path.endswith("/messages/" + MESSAGE["id"]) else None
        sources = self.sources()
        item = next(item for item in sources.discover() if item.source == "gmail")
        self.assertEqual((item.claim_id, item.error), ("C-0903", "INVALID_ATTACHMENT"))


if __name__ == "__main__":
    unittest.main()
