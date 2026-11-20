"""Payment routes retain same-origin, CSRF, role and legacy-export boundaries."""
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest

from poc.wayfarer_poc.application import Application
from poc.wayfarer_poc.auth import LocalAccounts
from poc.wayfarer_poc.http import POCServer


class PaymentHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        path = Path(cls.tmp.name) / 'state.sqlite'
        cls.app = Application(path, payment_workflow=True)
        cls.accounts = LocalAccounts(path)
        token = cls.accounts.ensure_bootstrap().read_text().strip()
        cls.accounts.setup(token,
            {'username': 'finance', 'display_name': 'Finance', 'password': 'fictional-finance-password'},
            {'username': 'engineer', 'display_name': 'Engineer', 'password': 'fictional-engineer-password'})
        cls.server = POCServer(('127.0.0.1', 0), cls.app, cls.accounts, Path(cls.tmp.name), demo_login=True)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True); cls.thread.start()
        cls.host = f'127.0.0.1:{cls.server.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close(); cls.thread.join(); cls.tmp.cleanup()

    def request(self, method, path, body=None, cookie=None, csrf=None):
        conn = http.client.HTTPConnection(self.host, timeout=5)
        headers = {'Host': self.host}
        if cookie: headers['Cookie'] = cookie
        if body is not None:
            headers.update({'Origin': 'http://' + self.host, 'Content-Type': 'application/json', 'X-CSRF-Token': csrf or self.server.anonymous_csrf})
        conn.request(method, '/api/poc/' + path, json.dumps(body) if body is not None else None, headers)
        response = conn.getresponse(); result = response.status, dict(response.getheaders()), response.read(); conn.close()
        return result

    def login(self, role):
        code, headers, content = self.request('POST', 'demo-login', {'role': role})
        self.assertEqual(code, 200)
        payload = json.loads(content); self.assertTrue(payload['payment_workflow'])
        return headers['Set-Cookie'].split(';')[0], payload['csrf_token']

    def test_finance_view_and_engineer_denial(self):
        cookie, csrf = self.login('finance')
        self.assertEqual(self.request('GET', 'payments', cookie=cookie)[0], 200)
        cookie, csrf = self.login('engineer')
        self.assertEqual(self.request('GET', 'payments', cookie=cookie)[0], 403)
        self.assertEqual(self.request('POST', 'settlement-approve', {'consent': True}, cookie, csrf)[0], 403)

    def test_mutations_require_csrf_and_consent(self):
        cookie, csrf = self.login('finance')
        self.assertEqual(self.request('POST', 'settlement-approve', {}, cookie)[0], 403)
        code, _, content = self.request('POST', 'settlement-approve', {}, cookie, csrf)
        self.assertEqual(code, 409); self.assertEqual(json.loads(content)['error'], 'CONSENT_REQUIRED')

    def test_old_full_entitlement_export_and_approval_are_disabled(self):
        cookie, csrf = self.login('finance')
        for route in ('review-prepare', 'review-decision', 'export-selection'):
            code, _, content = self.request('POST', route, {}, cookie, csrf)
            self.assertEqual(code, 409); self.assertEqual(json.loads(content)['error'], 'USE_PAYMENT_WORKSPACE')
        self.assertEqual(self.request('GET', 'export?batch_id=old', cookie=cookie)[0], 409)

    def test_anonymous_cannot_read_payment_history(self):
        self.assertEqual(self.request('GET', 'payments')[0], 401)
        self.assertEqual(self.request('GET', 'payment-run-history?run_id=anything&kind=payment')[0], 401)
