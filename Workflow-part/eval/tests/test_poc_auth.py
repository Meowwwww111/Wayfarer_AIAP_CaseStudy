"""Persistent local credentials and one-time setup, using disposable files."""
from contextlib import closing
from pathlib import Path
import sqlite3
import stat
import tempfile
import unittest

from poc.wayfarer_workflow.store import WorkflowError

try:
    from poc.wayfarer_poc.auth import LocalAccounts
except ImportError:
    LocalAccounts = None


class PocAuthTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(LocalAccounts, 'Persistent LocalAccounts is not implemented')
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'private.sqlite'
        self.now = 1_795_000_000.0
        self.accounts = LocalAccounts(self.path, clock=lambda: self.now)
        self.finance = {'username': 'finance.test', 'display_name': 'Test Finance', 'password': 'fictional-finance-passphrase'}
        self.engineer = {'username': 'engineer.test', 'display_name': 'Test Engineer', 'password': 'fictional-engineer-passphrase'}

    def setup_accounts(self):
        token_file = self.accounts.ensure_bootstrap()
        self.accounts.setup(token_file.read_text().strip(), self.finance, self.engineer)
        return token_file

    def test_bootstrap_is_private_stable_consumed_and_creates_only_two_server_roles(self):
        self.assertTrue(self.accounts.setup_required())
        token_file = self.accounts.ensure_bootstrap()
        token = token_file.read_text().strip()
        self.assertEqual(stat.S_IMODE(token_file.stat().st_mode), 0o600)
        self.assertEqual(self.accounts.ensure_bootstrap().read_text().strip(), token)
        self.assertEqual(self.accounts.setup(token, self.finance, self.engineer), {'setup_complete': True})
        self.assertFalse(token_file.exists())
        self.assertFalse(self.accounts.setup_required())
        self.assertIsNone(self.accounts.ensure_bootstrap())
        with self.assertRaisesRegex(WorkflowError, '^SETUP_COMPLETE$'):
            self.accounts.setup(token, self.finance, self.engineer)
        for account, role in ((self.finance, 'finance'), (self.engineer, 'engineer')):
            cookie, user, csrf = self.accounts.login(account['username'], account['password'])
            self.assertEqual(user.role, role)
            self.assertEqual(user.public()['identity_mode'], 'local password account')
            self.assertGreater(len(cookie), 30)
            self.assertGreater(len(csrf), 30)
        self.assertNotIn('approve', self.accounts.login(self.engineer['username'], self.engineer['password'])[1].principal.roles)

    def test_invalid_second_account_rolls_back_setup_and_keeps_capability_usable(self):
        token_file = self.accounts.ensure_bootstrap()
        token = token_file.read_text().strip()
        for invalid in ({**self.engineer, 'password': 'short'}, {**self.engineer, 'username': self.finance['username'].upper()}, {**self.engineer, 'role': 'finance'}):
            with self.subTest(invalid_keys=sorted(invalid)):
                with self.assertRaises(WorkflowError):
                    self.accounts.setup(token, self.finance, invalid)
                self.assertTrue(self.accounts.setup_required())
        self.accounts.setup(token, self.finance, self.engineer)
        self.assertFalse(self.accounts.setup_required())

    def test_expired_bootstrap_is_replaced_and_old_capability_is_rejected(self):
        path = self.accounts.ensure_bootstrap()
        first = path.read_text().strip()
        self.now += 86_401
        with self.assertRaisesRegex(WorkflowError, '^SETUP_TOKEN_INVALID$'):
            self.accounts.setup(first, self.finance, self.engineer)
        second_path = self.accounts.ensure_bootstrap()
        second = second_path.read_text().strip()
        self.assertNotEqual(first, second)
        self.accounts.setup(second, self.finance, self.engineer)

    def test_bootstrap_does_not_follow_a_symlink(self):
        path = self.accounts.ensure_bootstrap()
        path.unlink()
        other = Path(self.temp.name) / 'other.txt'
        other.write_text('PRIVATE_SENTINEL')
        path.symlink_to(other)
        with self.assertRaisesRegex(WorkflowError, '^BOOTSTRAP_UNAVAILABLE$'):
            self.accounts.ensure_bootstrap()
        self.assertEqual(other.read_text(), 'PRIVATE_SENTINEL')

    def test_passwords_and_cookie_tokens_are_not_stored_as_plaintext(self):
        self.engineer['password'] = self.finance['password']
        self.setup_accounts()
        cookie, _, csrf = self.accounts.login(self.finance['username'], self.finance['password'])
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute('SELECT password_salt,password_hash FROM app_accounts').fetchall()
        self.assertNotEqual(rows[0][0], rows[1][0])
        self.assertNotEqual(rows[0][1], rows[1][1])
        data = self.path.read_bytes()
        self.assertNotIn(self.finance['password'].encode(), data)
        self.assertNotIn(cookie.encode(), data)
        self.assertNotEqual(cookie, csrf)

    def test_sessions_survive_restart_and_revocation_is_persistent(self):
        self.setup_accounts()
        token, user, csrf = self.accounts.login(self.finance['username'].upper(), self.finance['password'])
        restarted = LocalAccounts(self.path, clock=lambda: self.now)
        self.assertEqual(restarted.resolve(token), (user, csrf))
        restarted.revoke(token)
        with self.assertRaisesRegex(WorkflowError, '^AUTHENTICATION_REQUIRED$'):
            self.accounts.resolve(token)
        self.accounts.revoke(token)

    def test_session_expiry_and_invalid_tokens_do_not_resolve(self):
        self.setup_accounts()
        token, _, _ = self.accounts.login(self.finance['username'], self.finance['password'])
        self.now += 43_201
        for value in (token, None, '', 'not-a-session', {'token': token}):
            with self.subTest(token_type=type(value).__name__):
                with self.assertRaisesRegex(WorkflowError, '^AUTHENTICATION_REQUIRED$'):
                    self.accounts.resolve(value)

    def test_unknown_and_wrong_password_errors_are_generic_and_rate_limited(self):
        self.setup_accounts()
        for username in ('unknown.test', self.finance['username']):
            with self.assertRaisesRegex(WorkflowError, '^INVALID_CREDENTIALS$'):
                self.accounts.login(username, 'wrong-but-long-test-password')
        for _ in range(4):
            with self.assertRaisesRegex(WorkflowError, '^INVALID_CREDENTIALS$'):
                self.accounts.login(self.finance['username'], 'wrong-but-long-test-password')
        with self.assertRaisesRegex(WorkflowError, '^AUTH_RATE_LIMITED$'):
            self.accounts.login(self.finance['username'], self.finance['password'])
        self.now += 301
        self.assertEqual(self.accounts.login(self.finance['username'], self.finance['password'])[1].role, 'finance')

    def test_demo_login_selects_existing_role_without_changing_accounts_or_passwords(self):
        self.assertTrue(callable(getattr(self.accounts, 'demo_login', None)), 'Demo sign-in is not implemented')
        self.setup_accounts()
        with closing(sqlite3.connect(self.path)) as db:
            original = db.execute('SELECT * FROM app_accounts ORDER BY role').fetchall()
        for account, role in ((self.finance, 'finance'), (self.engineer, 'engineer')):
            with self.subTest(role=role):
                _, existing, _ = self.accounts.login(account['username'], account['password'])
                token, user, csrf = self.accounts.demo_login(role)
                self.assertEqual(user, existing)
                self.assertEqual(self.accounts.resolve(token), (existing, csrf))
                self.assertNotEqual(token, csrf)
                self.assertNotIn(token.encode(), self.path.read_bytes())
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute('SELECT * FROM app_accounts ORDER BY role').fetchall(), original)

    def test_demo_login_requires_exact_role_and_existing_active_account(self):
        self.assertTrue(callable(getattr(self.accounts, 'demo_login_available', None)), 'Demo availability is not implemented')
        self.assertFalse(self.accounts.demo_login_available())
        with self.assertRaisesRegex(WorkflowError, '^DEMO_LOGIN_UNAVAILABLE$'):
            self.accounts.demo_login('finance')
        self.setup_accounts()
        self.assertTrue(self.accounts.demo_login_available())
        for role in ('Finance', ' finance', 'FO', 'admin', '', None, 1, {}, ['engineer']):
            with self.subTest(role=role):
                with self.assertRaisesRegex(WorkflowError, '^INVALID_DEMO_ROLE$'):
                    self.accounts.demo_login(role)
        with closing(sqlite3.connect(self.path)) as db:
            with db:
                db.execute("UPDATE app_accounts SET active=0 WHERE role='engineer'")
        self.assertFalse(self.accounts.demo_login_available())
        with self.assertRaisesRegex(WorkflowError, '^DEMO_LOGIN_UNAVAILABLE$'):
            self.accounts.demo_login('engineer')
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM app_sessions').fetchone()[0], 0)

    def test_demo_sessions_persist_expire_and_revoke_like_password_sessions(self):
        self.assertTrue(callable(getattr(self.accounts, 'demo_login', None)), 'Demo sign-in is not implemented')
        self.setup_accounts()
        token, user, csrf = self.accounts.demo_login('finance')
        independent, _, _ = self.accounts.login(self.finance['username'], self.finance['password'])
        restarted = LocalAccounts(self.path, clock=lambda: self.now)
        self.assertEqual(restarted.resolve(token), (user, csrf))
        restarted.revoke(token)
        with self.assertRaisesRegex(WorkflowError, '^AUTHENTICATION_REQUIRED$'):
            self.accounts.resolve(token)
        self.assertEqual(self.accounts.resolve(independent)[0], user)
        expiring, _, _ = self.accounts.demo_login('engineer')
        self.now += 43_199
        self.assertEqual(self.accounts.resolve(expiring)[0].role, 'engineer')
        self.now += 1
        with self.assertRaisesRegex(WorkflowError, '^AUTHENTICATION_REQUIRED$'):
            self.accounts.resolve(expiring)


if __name__ == '__main__':
    unittest.main()
