"""Actual HTTP boundaries of the fictional role-aware Finance workspace."""
from http.client import HTTPConnection
from io import BytesIO
import json
from pathlib import Path
import re
import tempfile
import threading
import unittest
from urllib.parse import urlencode
import zipfile

from eval.fixtures.harness_example import trusted_pack_fixture
from poc.wayfarer_workflow.authority import PackAuthority
from poc.wayfarer_workflow.harness import FinanceHarness
from poc.wayfarer_workflow.harness_dashboard import make_harness_server
from poc.wayfarer_workflow.identity import Principal
from poc.wayfarer_workflow.runner import build_batch


class HarnessDashboardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.pack = trusted_pack_fixture()
        self.batch = build_batch(self.pack)
        self.finance = Principal('http-finance', 'Demo Finance', frozenset({'read', 'intake', 'correct', 'validate', 'batch_create', 'approve', 'return', 'reject', 'export', 'reconcile', 'admin_context'}))
        self.service = FinanceHarness(self.root / 'harness.sqlite', PackAuthority(self.pack))
        self.service.import_batch(self.batch, self.finance, 'http-import')
        self.server = make_harness_server(self.service.path, port=0, export_dir=self.root / 'exports',
                                          frontend_dir=self.root / 'missing-frontend')
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.cookie = None
        status, _, page = self.request('GET', '/')
        self.assertEqual(status, 200)
        self.csrf = re.search(rb'name="csrf-token" content="([^"]+)"', page)[1].decode()
        self.run_id = self.batch['run_id']

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp.cleanup()

    def request(self, method, path, body=None, *, headers=None, raw=None):
        values = {'Host': '127.0.0.1:' + str(self.server.server_port)}
        if self.cookie:
            values['Cookie'] = self.cookie
        if body is not None or raw is not None:
            values.update({'Content-Type': 'application/json', 'X-Wayfarer-Token': self.csrf})
        values.update(headers or {})
        data = raw if raw is not None else json.dumps(body).encode() if body is not None else None
        connection = HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        try:
            connection.request(method, path, body=data, headers=values)
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def json_request(self, method, path, body=None, **kwargs):
        status, headers, data = self.request(method, path, body, **kwargs)
        return status, headers, json.loads(data)

    def login(self, profile_id):
        status, _, profiles = self.json_request('GET', '/api/harness/profiles')
        self.assertEqual(status, 200)
        profile = next(p for p in profiles if profile_id == p['profile_id'])
        status, headers, session = self.json_request('POST', '/api/harness/session', {'profile_id': profile['profile_id']})
        self.assertEqual(status, 200)
        self.cookie = headers['Set-Cookie'].split(';', 1)[0]
        return headers, session

    def queue(self):
        status, _, result = self.json_request('GET', '/api/harness/queue?' + urlencode({'run_id': self.run_id}))
        self.assertEqual(status, 200)
        return result

    def snapshot(self, key='http-snapshot'):
        selected = self.queue()['claims'][:1]
        status, _, snapshot = self.json_request('POST', '/api/harness/snapshot', {
            'run_id': self.run_id, 'claim_ids': [c['claim_id'] for c in selected],
            'expected_revisions': {c['claim_id']: c['revision_token'] for c in selected},
            'operation_key': key,
        })
        self.assertEqual(status, 200, snapshot)
        return snapshot

    def approve(self, snapshot, key='http-approve'):
        return self.json_request('POST', '/api/harness/decision', {
            'batch_id': snapshot['batch_id'], 'digest': snapshot['digest'], 'decision': 'approve',
            'consent': True, 'reason_code': None, 'operation_key': key,
        })

    def test_session_cookie_and_server_owned_identity_prevent_role_spoofing(self):
        self.assertEqual(self.json_request('GET', '/api/harness/queue')[0], 401)
        headers, session = self.login('finance')
        self.assertIn('HttpOnly', headers['Set-Cookie'])
        self.assertIn('SameSite=Strict', headers['Set-Cookie'])
        self.assertIn('local demo', session['identity_mode'])
        self.assertNotIn('token', session)
        status, _, body = self.json_request('POST', '/api/harness/session', {
            'profile_id': 'unknown', 'actor': 'administrator', 'roles': ['Finance'],
        })
        self.assertEqual(status, 400)
        self.assertEqual(body, {'error': 'INVALID_REQUEST'})
        selected = self.queue()['claims'][:1]
        status, _, _ = self.json_request('POST', '/api/harness/snapshot', {
            'run_id': self.run_id, 'claim_ids': [c['claim_id'] for c in selected],
            'expected_revisions': {c['claim_id']: c['revision_token'] for c in selected},
            'actor': 'administrator', 'roles': ['Finance'], 'operation_key': 'spoof',
        })
        self.assertEqual(status, 400)

    def test_selected_snapshot_requires_consent_and_exports_only_exact_members(self):
        self.login('finance')
        snapshot = self.snapshot()
        self.assertEqual(len(snapshot['members']), 1)
        status, _, body = self.json_request('POST', '/api/harness/decision', {
            'batch_id': snapshot['batch_id'], 'digest': snapshot['digest'], 'decision': 'approve',
            'consent': False, 'reason_code': None, 'operation_key': 'no-consent',
        })
        self.assertEqual(status, 409, body)
        status, _, body = self.json_request('POST', '/api/harness/decision', {
            'batch_id': snapshot['batch_id'], 'digest': snapshot['digest'], 'decision': 'approve',
            'operation_key': 'missing-consent',
        })
        self.assertEqual(status, 400, body)
        status, _, body = self.json_request('POST', '/api/harness/decision', {
            'batch_id': snapshot['batch_id'], 'digest': snapshot['digest'], 'decision': 'approve',
            'consent': 'true', 'operation_key': 'string-consent',
        })
        self.assertEqual(status, 409, body)
        self.assertEqual(self.approve(snapshot)[0], 200)
        status, headers, workbook = self.request('POST', '/api/harness/export', {
            'batch_id': snapshot['batch_id'], 'digest': snapshot['digest'], 'operation_key': 'http-export',
        })
        self.assertEqual(status, 200)
        self.assertIn('spreadsheetml', headers['Content-Type'])
        self.assertTrue(workbook.startswith(b'PK'))
        with zipfile.ZipFile(BytesIO(workbook)) as archive:
            sheet = archive.read('xl/worksheets/sheet1.xml').decode()
        self.assertIn(snapshot['members'][0]['claim_id'], sheet)
        for unselected in self.queue()['claims'][1:]:
            self.assertNotIn(unselected['claim_id'], sheet)
        status, _, operation = self.json_request('GET', '/api/harness/operation?operation_key=http-export')
        self.assertEqual(status, 200)
        self.assertEqual(operation['status'], 'Complete')

    def test_recovery_audit_and_downstream_confirmations_use_the_same_snapshot(self):
        self.login('finance')
        snapshot = self.snapshot()
        self.assertEqual(self.approve(snapshot)[0], 200)
        self.assertEqual(self.request('POST', '/api/harness/export', {
            'batch_id': snapshot['batch_id'], 'digest': snapshot['digest'], 'operation_key': 'http-export-recover',
        })[0], 200)
        status, _, recovered = self.json_request('POST', '/api/harness/recover', {'operation_key': 'http-export-recover'})
        self.assertEqual(status, 200, recovered)
        status, _, result = self.json_request('POST', '/api/harness/downstream', {
            'batch_id': snapshot['batch_id'], 'event': 'IMPORT_CONFIRMED',
            'evidence_ref': 'DEMO-IMPORT-001', 'expected_digest': snapshot['digest'], 'operation_key': 'http-import-confirmed',
        })
        self.assertEqual(status, 200, result)
        status, _, detail = self.json_request('GET', '/api/harness/batch?' + urlencode({'batch_id': snapshot['batch_id']}))
        self.assertEqual(status, 200)
        self.assertEqual(detail['downstream'][-1]['event'], 'IMPORT_CONFIRMED')
        status, _, history = self.json_request('GET', '/api/harness/audit?' + urlencode({'run_id': self.run_id}))
        self.assertEqual(status, 200)
        self.assertTrue(history)

    def test_context_change_reaches_service_and_invalidates_review(self):
        self.login('finance')
        snapshot = self.snapshot()
        self.assertEqual(self.approve(snapshot)[0], 200)
        status, _, result = self.json_request('POST', '/api/harness/context', {
            'run_id': self.run_id, 'patch': {'policy_version': 'example-v2'}, 'operation_key': 'http-context',
        })
        self.assertEqual(status, 200, result)
        self.assertEqual(self.queue()['context']['policy_version'], 'example-v2')
        self.assertEqual(self.request('POST', '/api/harness/export', {
            'batch_id': snapshot['batch_id'], 'digest': snapshot['digest'], 'operation_key': 'http-context-stale',
        })[0], 409)

    def test_correction_is_unverified_and_invalidates_approved_export(self):
        self.login('finance')
        snapshot = self.snapshot()
        self.assertEqual(self.approve(snapshot)[0], 200)
        claim = self.queue()['claims'][0]
        status, _, corrected = self.json_request('POST', '/api/harness/correct', {
            'run_id': self.run_id, 'claim_id': claim['claim_id'], 'patch': {'rooming_guests': 31},
            'expected_revision': claim['revision_token'], 'reason_code': 'EVIDENCE_CORRECTION',
            'operation_key': 'http-correct',
        })
        self.assertEqual(status, 200, corrected)
        current = self.queue()['claims'][0]
        self.assertEqual(current['state'], 'ExtractedUnverified')
        self.assertEqual(self.request('POST', '/api/harness/export', {
            'batch_id': snapshot['batch_id'], 'digest': snapshot['digest'], 'operation_key': 'stale-export',
        })[0], 409)
        status, _, validated = self.json_request('POST', '/api/harness/validate', {
            'run_id': self.run_id, 'claim_id': current['claim_id'],
            'expected_revision': current['revision_token'], 'operation_key': 'http-validate',
        })
        self.assertEqual(status, 200, validated)
        self.assertNotEqual(self.queue()['claims'][0]['state'], 'ExtractedUnverified')

    def test_read_only_session_cannot_create_snapshot_or_decide(self):
        self.login('finance')
        snapshot = self.snapshot()
        self.login('auditor')
        self.assertTrue(self.queue()['claims'])
        self.assertEqual(self.approve(snapshot, 'read-only-approve')[0], 403)
        claim = self.queue()['claims'][0]
        status, _, _ = self.json_request('POST', '/api/harness/snapshot', {
            'run_id': self.run_id, 'claim_ids': [claim['claim_id']],
            'expected_revisions': {claim['claim_id']: claim['revision_token']}, 'operation_key': 'read-only-snapshot',
        })
        self.assertEqual(status, 403)

    def test_transport_guards_and_content_free_errors(self):
        self.login('finance')
        for headers in ({'X-Wayfarer-Token': ''}, {'X-Wayfarer-Token': '\u00e9'},
                        {'Origin': 'https://untrusted.example'}, {'Host': 'untrusted.example'}):
            with self.subTest(headers=headers):
                status, _, result = self.json_request('POST', '/api/harness/session', {'profile_id': 'unknown'}, headers=headers)
                self.assertEqual(status, 403)
                self.assertEqual(result, {'error': 'LOCAL_SESSION_REQUIRED'})
        for raw in (b'{"profile_id":"one","profile_id":"two"}',
                    b'{"profile_id":NaN}', b'{"profile_id":' + b'[' * 1500 + b'1' + b']' * 1500 + b'}',
                    b'{"profile_id":"' + b'A' * 33000 + b'"}'):
            with self.subTest(size=len(raw)):
                status, _, result = self.json_request('POST', '/api/harness/session', raw=raw)
                self.assertEqual(status, 400)
                self.assertEqual(result, {'error': 'INVALID_REQUEST'})
        self.assertEqual(self.request('GET', '/../../.env')[0], 404)
        self.assertEqual(self.request('GET', '/api/harness/export?path=../../.env')[0], 404)
        self.assertEqual(self.request('GET', '/api/harness/queue', headers={'Host': 'untrusted.example'})[0], 403)

    def test_page_exposes_role_workflow_and_no_client_actor_input(self):
        _, _, page = self.request('GET', '/')
        for fragment in (b'local demo', b'id="profiles"', b'id="snapshotMembers"', b'id="consent"',
                         b'id="operationKey"', b'crypto.randomUUID()', b'ExtractedUnverified'):
            self.assertIn(fragment, page)
        self.assertNotIn(b'id="officer"', page)
        self.assertNotIn(b'correctionActor', page)


if __name__ == '__main__':
    unittest.main()
