import json
from pathlib import Path
import re
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from eval.tests.test_workflow_store import example_batch
from poc.wayfarer_workflow.dashboard import make_server
from poc.wayfarer_workflow.store import WorkflowStore


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.store = WorkflowStore(root / 'workflow.sqlite')
        self.current = self.store.ingest(example_batch())
        self.server = make_server(self.store.path, port=0, export_dir=root / 'exports')
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = 'http://127.0.0.1:' + str(self.server.server_port)
        with urlopen(self.url) as response:
            page = response.read().decode()
        self.token = re.search(r'name="csrf-token" content="([^"]+)"', page)[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp.cleanup()

    def post(self, route, body, *, token=True, origin=None):
        headers = {'Content-Type': 'application/json'}
        if token:
            headers['X-Wayfarer-Token'] = self.token
        if origin:
            headers['Origin'] = origin
        request = Request(self.url + route, data=json.dumps(body).encode(), headers=headers, method='POST')
        try:
            response = urlopen(request)
        except HTTPError as error:
            response = error
        with response:
            return response.status, response.headers, response.read()

    def test_browser_approval_and_spreadsheet_require_fresh_explicit_action(self):
        body = {'run_id': 'demo-run', 'fingerprint': self.current['fingerprint'], 'actor': 'Demo Finance officer'}
        self.assertEqual(self.post('/api/export', body)[0], 409)
        self.assertEqual(self.post('/api/approve', body, token=False)[0], 403)
        self.assertEqual(self.post('/api/approve', body, origin='https://untrusted.example')[0], 403)
        self.assertEqual(self.post('/api/approve', {**body, 'fingerprint': 'stale'})[0], 409)
        self.assertEqual(self.post('/api/approve', body)[0], 200)
        status, headers, data = self.post('/api/export', body)
        self.assertEqual(status, 200)
        self.assertIn('spreadsheetml', headers['Content-Type'])
        self.assertTrue(data.startswith(b'PK'))
        correction = {**body, 'claim_id': 'C-TEST', 'patch': {'rooming_guests': 31}, 'reason': 'Verified hotel count'}
        self.assertEqual(self.post('/api/correct', correction)[0], 200)
        self.assertEqual(self.post('/api/export', body)[0], 409)

    def test_bad_payloads_and_unrelated_routes_have_safe_failures(self):
        status, _, data = self.post('/api/approve', {'run_id': '../../secrets'})
        self.assertIn(status, (400, 409))
        self.assertNotIn(b'Traceback', data)
        with self.assertRaises(HTTPError) as caught:
            urlopen(self.url + '/../../.env')
        self.assertEqual(caught.exception.code, 404)
        caught.exception.close()

    def test_non_ascii_session_token_returns_a_finite_denial(self):
        request = Request(self.url + '/api/approve', data=b'{}', method='POST',
                          headers={'Content-Type': 'application/json', 'X-Wayfarer-Token': '\u00e9'})
        with self.assertRaises(HTTPError) as caught:
            urlopen(request)
        self.assertEqual(caught.exception.code, 403)
        caught.exception.close()

    def test_deeply_nested_json_is_rejected_without_disconnect_or_state_change(self):
        raw = (b'{"run_id":"demo-run","fingerprint":"' + self.current['fingerprint'].encode()
               + b'","claim_id":"C-TEST","patch":{"days":' + b'[' * 1500 + b'1' + b']' * 1500
               + b'},"actor":"Demo officer","reason":"Verified"}')
        request = Request(self.url + '/api/correct', data=raw, method='POST',
                          headers={'Content-Type': 'application/json', 'X-Wayfarer-Token': self.token})
        with self.assertRaises(HTTPError) as caught:
            urlopen(request)
        self.assertEqual(caught.exception.code, 400)
        caught.exception.close()
        self.assertEqual(self.store.get_run('demo-run')['fingerprint'], self.current['fingerprint'])


if __name__ == '__main__':
    unittest.main()
