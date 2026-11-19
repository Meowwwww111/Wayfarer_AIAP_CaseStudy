"""Exercise the real HTTP/auth boundary with disposable accounts and assets."""
from contextlib import closing
import http.client
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from poc.wayfarer_poc.auth import LocalAccounts
from poc.wayfarer_poc.common import require_role
from poc.wayfarer_poc.http import POCServer


class BoundaryApp:
    payment_workflow = False

    def export_selection(self, user, body):
        require_role(user, 'finance')
        return b'PK-combined-approval-report'

    def document_file(self, user, *_args):
        require_role(user, 'finance')
        return b'%PDF-FICTIONAL-ORIGINAL'

    def __getattr__(self, name):
        def call(user, *args):
            require_role(user, 'engineer' if name.startswith('engineering') or name == 'run_job' else 'finance')
            return {'boundary': name}
        return call


class POCHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        root = Path(cls.temporary.name)
        cls.accounts = LocalAccounts(root / 'accounts.sqlite')
        token = cls.accounts.ensure_bootstrap().read_text().strip()
        cls.accounts.setup(token, {'username': 'finance', 'display_name': 'Finance', 'password': 'fictional-fo-password'},
                           {'username': 'engineer', 'display_name': 'Engineer', 'password': 'fictional-ai-password'})
        cls.web = root / 'web'; cls.web.mkdir()
        (cls.web / 'index.html').write_text('<html><head></head><body>Connected app</body></html>')
        (cls.web / 'private.json').write_text('{"secret":"must-not-serve"}')
        (cls.web / 'assets').mkdir(); (cls.web / 'assets' / 'safe.js').write_text('export default 1;')
        cls.server = POCServer(('127.0.0.1', 0), BoundaryApp(), cls.accounts, cls.web)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True); cls.thread.start()
        cls.host = f'127.0.0.1:{cls.server.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close(); cls.thread.join(); cls.temporary.cleanup()

    def request(self, method, path, body=None, *, headers=None, cookie=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        actual = {'Host': self.host}
        if body is not None:
            body = json.dumps(body) if isinstance(body, dict) else body
            actual.update({'Content-Type': 'application/json', 'Origin': 'http://' + self.host, 'X-CSRF-Token': self.server.anonymous_csrf})
        if cookie:
            actual['Cookie'] = cookie
        actual.update(headers or {})
        conn.request(method, path, body, actual)
        response = conn.getresponse(); data = response.read(); result = (response.status, dict(response.getheaders()), data)
        conn.close(); return result

    def login(self, role='finance'):
        password = 'fictional-fo-password' if role == 'finance' else 'fictional-ai-password'
        status, headers, data = self.request('POST', '/api/poc/login', {'username': role, 'password': password, 'role': 'finance'})
        self.assertEqual(status, 200)
        self.assertIn('HttpOnly', headers['Set-Cookie']); self.assertIn('SameSite=Strict', headers['Set-Cookie'])
        return headers['Set-Cookie'].split(';')[0], json.loads(data)['csrf_token']

    def test_combined_export_requires_finance_and_csrf_and_returns_workbook(self):
        cookie, csrf = self.login()
        status, headers, data = self.request('POST', '/api/poc/export-selection', {'claims': []},
            cookie=cookie, headers={'X-CSRF-Token': csrf})
        self.assertEqual(status, 200)
        self.assertEqual(headers['Content-Type'], 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        self.assertTrue(data.startswith(b'PK'))
        self.assertEqual(self.request('POST', '/api/poc/export-selection', {}, cookie=cookie)[0], 403)
        engineer, token = self.login('engineer')
        self.assertEqual(self.request('POST', '/api/poc/export-selection', {}, cookie=engineer,
            headers={'X-CSRF-Token': token})[0], 403)

    def test_intake_status_and_scan_require_engineer_and_csrf(self):
        from poc.wayfarer_poc.application import Application
        class Worker:
            scans = 0
            def status(self):
                return {'enabled': True, 'sources': []}
            def request_poll(self):
                self.scans += 1
                return {'requested': True}
        with tempfile.TemporaryDirectory() as root:
            app = Application(Path(root) / 'state.sqlite')
            with patch.object(self.server, 'application', app):
                self.assertEqual(self.request('GET', '/api/poc/intake')[0], 401)
                fo_cookie, fo_csrf = self.login()
                self.assertEqual(self.request('GET', '/api/poc/intake', cookie=fo_cookie)[0], 403)
                self.assertEqual(self.request('POST', '/api/poc/intake/poll', {}, cookie=fo_cookie, headers={'X-CSRF-Token': fo_csrf})[0], 403)
                cookie, csrf = self.login('engineer')
                status, _, body = self.request('GET', '/api/poc/intake', cookie=cookie)
                self.assertEqual(status, 200)
                self.assertFalse(json.loads(body)['enabled'])
                worker = Worker(); app.intake_worker = worker
                self.assertEqual(self.request('POST', '/api/poc/intake/poll', {}, cookie=cookie)[0], 403)
                self.assertEqual(self.request('POST', '/api/poc/intake/poll', {}, cookie=cookie, headers={'X-CSRF-Token': csrf})[0], 200)
                self.assertEqual(worker.scans, 1)
                self.assertEqual(self.request('POST', '/api/poc/intake/poll', {'approve': True}, cookie=cookie, headers={'X-CSRF-Token': csrf})[0], 409)
                self.assertEqual(worker.scans, 1)

    def test_assets_inject_anonymous_csrf_and_block_private_traversal(self):
        status, headers, data = self.request('GET', '/')
        self.assertEqual(status, 200); self.assertIn(self.server.anonymous_csrf.encode(), data)
        self.assertIn("object-src 'none'", headers['Content-Security-Policy'])
        for path in ['/private.json', '/%2e%2e/private.json', '/assets/%2e%2e/private.json', '/assets/%5cprivate.json']:
            with self.subTest(path=path):
                self.assertEqual(self.request('GET', path)[0], 404)
        self.assertEqual(self.request('GET', '/assets/safe.js')[0], 200)

    def test_assets_reject_hidden_unknown_types_symlinks_and_encoded_aliases(self):
        assets = self.web / 'assets'
        for name in ('.env', 'source.js.map', 'private.json', 'private.txt', 'page.html'):
            (assets / name).write_text('FICTIONAL_PRIVATE_SENTINEL')
        (assets / 'alias.js').symlink_to(assets / 'safe.js')
        (assets / 'outside.js').symlink_to(self.web / 'private.json')
        paths = ['/assets/.env', '/assets/source.js.map', '/assets/private.json', '/assets/private.txt',
                 '/assets/page.html', '/assets/alias.js', '/assets/outside.js', '/assets/%73afe.js',
                 '/assets//safe.js', '/assets/./safe.js']
        for path in paths:
            with self.subTest(path=path):
                status, _, data = self.request('GET', path)
                self.assertEqual(status, 404)
                self.assertNotIn(b'FICTIONAL_PRIVATE_SENTINEL', data)

    def test_static_asset_allowlist_keeps_browser_types_and_mime(self):
        types = {'pdf.worker.mjs': 'text/javascript', 'theme.css': 'text/css', 'font.woff2': 'font/woff2', 'font.woff': 'font/woff',
                 'icon.svg': 'image/svg+xml', 'photo.png': 'image/png', 'photo.jpg': 'image/jpeg',
                 'photo.jpeg': 'image/jpeg', 'photo.webp': 'image/webp', 'favicon.ico': 'image/'}
        for name, expected in types.items():
            (self.web / 'assets' / name).write_bytes(b'FICTIONAL_ASSET')
            with self.subTest(name=name):
                status, headers, data = self.request('GET', '/assets/' + name)
                self.assertEqual(status, 200)
                self.assertTrue(headers['Content-Type'].startswith(expected))
                self.assertEqual(data, b'FICTIONAL_ASSET')

    def test_anonymous_cannot_read_claims_flags_jobs_or_preferences(self):
        for endpoint in ['queue', 'flags', 'engineering', 'jobs', 'preferences', 'document', 'document-file']:
            with self.subTest(endpoint=endpoint):
                self.assertEqual(self.request('GET', '/api/poc/' + endpoint)[0], 401)

    def test_original_document_response_is_inline_private_pdf_for_finance(self):
        finance, _ = self.login('finance')
        status, headers, content = self.request('GET', '/api/poc/document-file?document_id=opaque&expected_digest=pinned', cookie=finance)
        self.assertEqual(status, 200)
        self.assertEqual(content, b'%PDF-FICTIONAL-ORIGINAL')
        self.assertEqual(headers['Content-Type'], 'application/pdf')
        self.assertEqual(headers['Cache-Control'], 'no-store')
        self.assertEqual(headers['X-Content-Type-Options'], 'nosniff')
        self.assertTrue(headers['Content-Disposition'].startswith('inline;'))
        self.assertIn("worker-src 'self'", headers['Content-Security-Policy'])
        engineer, _ = self.login('engineer')
        self.assertEqual(self.request('GET', '/api/poc/document-file', cookie=engineer)[0], 403)

    def test_host_and_origin_reject_foreign_sites_and_forwarding_headers(self):
        self.assertEqual(self.request('GET', '/', headers={'Host': 'attacker.example'})[0], 403)
        for origin in ['https://' + self.host, 'http://attacker.example', 'null']:
            self.assertEqual(self.request('POST', '/api/poc/login', {}, headers={'Origin': origin})[0], 403)
        # A loopback forwarded port is allowed only with its exact local origin.
        status = self.request('POST', '/api/poc/login', {}, headers={'Host': 'localhost:17777', 'Origin': 'http://localhost:17777', 'X-Forwarded-Host': 'attacker.example'})[0]
        self.assertNotEqual(status, 403)

    def test_mutations_require_session_specific_csrf_and_server_role(self):
        cookie, csrf = self.login('engineer')
        status, _, data = self.request('GET', '/api/poc/session', cookie=cookie)
        self.assertEqual(status, 200); self.assertEqual(json.loads(data)['user']['role'], 'engineer')
        self.assertEqual(self.request('POST', '/api/poc/review-prepare', {}, cookie=cookie)[0], 403)
        status, _, data = self.request('POST', '/api/poc/review-prepare', {}, cookie=cookie, headers={'X-CSRF-Token': csrf})
        self.assertEqual(status, 403); self.assertEqual(json.loads(data)['error'], 'PERMISSION_DENIED')
        self.assertEqual(self.request('POST', '/api/poc/job', {}, cookie=cookie, headers={'X-CSRF-Token': csrf})[0], 200)

    def test_logout_revokes_cookie_at_server(self):
        cookie, csrf = self.login()
        self.assertEqual(self.request('GET', '/api/poc/queue', cookie=cookie)[0], 200)
        self.assertEqual(self.request('POST', '/api/poc/logout', {}, cookie=cookie, headers={'X-CSRF-Token': csrf})[0], 200)
        self.assertEqual(self.request('GET', '/api/poc/queue', cookie=cookie)[0], 401)

    def test_login_rotates_incoming_session_without_revoking_an_independent_device(self):
        previous, previous_csrf = self.login('finance')
        independent, _ = self.login('finance')
        status, headers, data = self.request('POST', '/api/poc/login',
            {'username': 'engineer', 'password': 'fictional-ai-password'}, cookie=previous,
            headers={'X-CSRF-Token': previous_csrf})
        self.assertEqual(status, 200)
        replacement = headers['Set-Cookie'].split(';', 1)[0]
        new_csrf = json.loads(data)['csrf_token']
        self.assertEqual(self.request('GET', '/api/poc/queue', cookie=previous)[0], 401)
        status, _, session = self.request('GET', '/api/poc/session', cookie=replacement)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(session)['user']['role'], 'engineer')
        self.assertEqual(self.request('GET', '/api/poc/queue', cookie=independent)[0], 200)
        self.assertEqual(self.request('POST', '/api/poc/logout', {}, cookie=replacement,
            headers={'X-CSRF-Token': new_csrf})[0], 200)
        self.assertEqual(self.request('GET', '/api/poc/queue', cookie=independent)[0], 200)

    def test_duplicate_json_nonfinite_values_and_oversized_body_rejected(self):
        for raw in ['{"username":"finance","username":"engineer"}', '{"value":NaN}', '[]', '{bad}']:
            with self.subTest(raw=raw):
                status, _, data = self.request('POST', '/api/poc/login', raw)
                self.assertEqual(status, 409); self.assertEqual(json.loads(data)['error'], 'INVALID_REQUEST')
        self.assertEqual(self.request('POST', '/api/poc/login', '{}', headers={'Content-Length': '2000001'})[0], 409)

    def test_setup_capability_is_not_served_after_setup(self):
        status, _, data = self.request('POST', '/api/poc/setup', {'setup_token': 'invented', 'finance': {}, 'engineer': {}})
        self.assertEqual(status, 409); self.assertEqual(json.loads(data)['error'], 'SETUP_COMPLETE')
        self.assertNotIn(b'fictional-fo-password', data)

    def test_demo_login_is_disabled_by_default_and_sessions_advertise_it(self):
        status, _, data = self.request('GET', '/api/poc/session')
        self.assertEqual(status, 200)
        self.assertIs(json.loads(data).get('demo_login_available'), False)
        status, headers, data = self.request('POST', '/api/poc/demo-login', {'role': 'finance'})
        self.assertEqual(status, 403)
        self.assertEqual(json.loads(data), {'error': 'DEMO_LOGIN_DISABLED'})
        self.assertNotIn('Set-Cookie', headers)
        cookie, _ = self.login()
        self.assertIs(json.loads(self.request('GET', '/api/poc/session', cookie=cookie)[2])['demo_login_available'], False)

    def test_enabled_demo_login_uses_real_roles_and_normal_private_session_cookies(self):
        with patch.object(self.server, 'demo_login', True, create=True):
            self.assertIs(json.loads(self.request('GET', '/api/poc/session')[2]).get('demo_login_available'), True)
            for role, route in (('finance', 'queue'), ('engineer', 'engineering')):
                with self.subTest(role=role):
                    status, headers, data = self.request('POST', '/api/poc/demo-login', {'role': role})
                    self.assertEqual(status, 200)
                    payload = json.loads(data)
                    self.assertEqual(payload['user']['role'], role)
                    self.assertEqual(payload['user']['username'], role)
                    self.assertFalse(payload['setup_required'])
                    self.assertTrue(payload['demo_login_available'])
                    self.assertNotIn('password', payload)
                    for directive in ('HttpOnly', 'SameSite=Strict', 'Path=/', 'Max-Age=43200'):
                        self.assertIn(directive, headers['Set-Cookie'])
                    cookie = headers['Set-Cookie'].split(';', 1)[0]
                    self.assertEqual(self.request('GET', '/api/poc/' + route, cookie=cookie)[0], 200)
                    self.assertEqual(self.request('POST', '/api/poc/logout', {}, cookie=cookie,
                        headers={'X-CSRF-Token': payload['csrf_token']})[0], 200)
                    self.assertEqual(self.request('GET', '/api/poc/' + route, cookie=cookie)[0], 401)

    def test_demo_login_rejects_extra_identity_fields_invalid_roles_and_inactive_account(self):
        with patch.object(self.server, 'demo_login', True, create=True):
            for body, error in (({}, 'INVALID_REQUEST'), ({'role': 'finance', 'username': 'engineer'}, 'INVALID_REQUEST'),
                                ({'role': 'finance', 'password': 'ignored'}, 'INVALID_REQUEST'),
                                ({'role': 'engineer', 'actor_id': 'chosen'}, 'INVALID_REQUEST'),
                                ({'role': 'FO'}, 'INVALID_DEMO_ROLE'), ({'role': None}, 'INVALID_DEMO_ROLE')):
                with self.subTest(body=body):
                    status, headers, data = self.request('POST', '/api/poc/demo-login', body)
                    self.assertEqual(status, 409)
                    self.assertEqual(json.loads(data), {'error': error})
                    self.assertNotIn('Set-Cookie', headers)
            with closing(sqlite3.connect(self.accounts.path)) as db:
                with db:
                    db.execute("UPDATE app_accounts SET active=0 WHERE role='engineer'")
            try:
                self.assertIs(json.loads(self.request('GET', '/api/poc/session')[2]).get('demo_login_available'), False)
                status, headers, data = self.request('POST', '/api/poc/demo-login', {'role': 'engineer'})
                self.assertEqual(status, 409)
                self.assertEqual(json.loads(data), {'error': 'DEMO_LOGIN_UNAVAILABLE'})
                self.assertNotIn('Set-Cookie', headers)
            finally:
                with closing(sqlite3.connect(self.accounts.path)) as db:
                    with db:
                        db.execute("UPDATE app_accounts SET active=1 WHERE role='engineer'")

    def test_demo_login_retains_origin_host_and_anonymous_or_session_csrf_checks(self):
        with patch.object(self.server, 'demo_login', True, create=True):
            for headers, error in (({'Host': 'attacker.example'}, 'LOCAL_HOST_REQUIRED'),
                                   ({'Origin': 'http://attacker.example'}, 'INVALID_ORIGIN'),
                                   ({'Origin': 'null'}, 'INVALID_ORIGIN'),
                                   ({'X-CSRF-Token': ''}, 'CSRF_INVALID')):
                with self.subTest(headers=headers):
                    status, response_headers, data = self.request('POST', '/api/poc/demo-login', {'role': 'finance'}, headers=headers)
                    self.assertEqual(status, 403)
                    self.assertEqual(json.loads(data), {'error': error})
                    self.assertNotIn('Set-Cookie', response_headers)
            cookie, csrf = self.login('finance')
            status, _, data = self.request('POST', '/api/poc/demo-login', {'role': 'engineer'}, cookie=cookie)
            self.assertEqual(status, 403)
            self.assertEqual(json.loads(data), {'error': 'CSRF_INVALID'})
            self.assertEqual(self.request('GET', '/api/poc/queue', cookie=cookie)[0], 200)
            self.assertEqual(self.request('POST', '/api/poc/demo-login', {'role': 'engineer'}, cookie=cookie,
                headers={'X-CSRF-Token': csrf})[0], 200)

    def test_demo_login_rotates_current_session_and_preserves_an_independent_device(self):
        previous, previous_csrf = self.login('finance')
        independent, _ = self.login('finance')
        with patch.object(self.server, 'demo_login', True, create=True):
            status, headers, data = self.request('POST', '/api/poc/demo-login', {'role': 'engineer'}, cookie=previous,
                headers={'X-CSRF-Token': previous_csrf})
            self.assertEqual(status, 200)
            replacement = headers['Set-Cookie'].split(';', 1)[0]
            self.assertNotEqual(replacement, previous)
            self.assertNotEqual(json.loads(data)['csrf_token'], previous_csrf)
            self.assertEqual(self.request('GET', '/api/poc/queue', cookie=previous)[0], 401)
            self.assertEqual(self.request('GET', '/api/poc/queue', cookie=independent)[0], 200)
            self.assertEqual(self.request('GET', '/api/poc/engineering', cookie=replacement)[0], 200)

    def test_server_and_cli_allow_explicit_demo_login_opt_in(self):
        server = POCServer(('127.0.0.1', 0), BoundaryApp(), self.accounts, self.web, demo_login=True)
        self.addCleanup(server.server_close)
        self.assertTrue(server.demo_login)
        result = subprocess.run([sys.executable, '-m', 'poc.wayfarer_poc', '--help'], capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0)
        self.assertIn('--demo-login', result.stdout)
