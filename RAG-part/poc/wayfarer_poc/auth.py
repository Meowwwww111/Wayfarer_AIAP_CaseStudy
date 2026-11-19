"""Private one-time setup and persistent, revocable local password sessions."""
from contextlib import contextmanager
import hashlib
import hmac
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
import tempfile
import time

from .common import AppUser
from poc.wayfarer_workflow.store import WorkflowError


SESSION_SECONDS = 12 * 60 * 60
BOOTSTRAP_SECONDS = 24 * 60 * 60
_USERNAME = re.compile(r'[a-z0-9][a-z0-9_.-]{2,63}\Z')
_TOKEN = re.compile(r'[A-Za-z0-9_-]{32,128}\Z')
_HASH_VERSION = 'scrypt-n32768-r8-p3-v1'


def _digest(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def _password_hash(password, salt):
    return hashlib.scrypt(password.encode('utf-8'), salt=salt, n=32768, r=8, p=3,
                          dklen=64, maxmem=64 * 1024 * 1024)


class LocalAccounts:
    def __init__(self, path, *, clock=None):
        self.path = Path(path)
        self.clock = clock or time.time
        self.bootstrap_path = self.path.with_name(self.path.name + '.bootstrap-token')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            try:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    raise WorkflowError('STATE_UNAVAILABLE')
                os.fchmod(fd, 0o600)
            finally:
                os.close(fd)
        except OSError:
            raise WorkflowError('STATE_UNAVAILABLE') from None
        with self._tx() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS app_accounts(
                actor_id TEXT PRIMARY KEY,username TEXT NOT NULL UNIQUE,
                display_name TEXT NOT NULL,role TEXT NOT NULL UNIQUE,
                password_salt BLOB NOT NULL,password_hash BLOB NOT NULL,
                password_version TEXT NOT NULL,active INTEGER NOT NULL,
                created_at REAL NOT NULL,CHECK(role IN ('finance','engineer')))''')
            db.execute('''CREATE TABLE IF NOT EXISTS app_sessions(
                token_hash TEXT PRIMARY KEY,actor_id TEXT NOT NULL,csrf_token TEXT NOT NULL,
                created_at REAL NOT NULL,expires_at REAL NOT NULL,revoked_at REAL)''')
            db.execute('''CREATE TABLE IF NOT EXISTS app_bootstrap(
                singleton INTEGER PRIMARY KEY CHECK(singleton=1),token_hash TEXT NOT NULL,
                expires_at REAL NOT NULL,consumed_at REAL)''')
            db.execute('''CREATE TABLE IF NOT EXISTS app_login_attempts(
                username TEXT PRIMARY KEY,failures INTEGER NOT NULL,
                window_start REAL NOT NULL,locked_until REAL NOT NULL)''')

    @contextmanager
    def _tx(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except BaseException as error:
            db.rollback()
            if isinstance(error, sqlite3.Error):
                raise WorkflowError('STATE_UNAVAILABLE') from None
            raise
        finally:
            db.close()

    def setup_required(self):
        with self._tx() as db:
            return db.execute('SELECT count(*) FROM app_accounts').fetchone()[0] == 0

    def _read_bootstrap(self):
        try:
            fd = os.open(self.bootstrap_path, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(fd, 'r', encoding='ascii') as stream:
                info = os.fstat(stream.fileno())
                if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                        or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600):
                    raise WorkflowError('BOOTSTRAP_UNAVAILABLE')
                token = stream.read(256).strip()
                if not _TOKEN.fullmatch(token):
                    raise WorkflowError('BOOTSTRAP_UNAVAILABLE')
                return token
        except FileNotFoundError:
            return None
        except (OSError, UnicodeError):
            raise WorkflowError('BOOTSTRAP_UNAVAILABLE') from None

    def _write_bootstrap(self, token):
        self._read_bootstrap()  # Refuse unsafe existing paths before replacement.
        temporary = None
        try:
            fd, temporary = tempfile.mkstemp(prefix=self.bootstrap_path.name + '.', dir=self.path.parent)
            with os.fdopen(fd, 'w', encoding='ascii') as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(token + '\n')
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.bootstrap_path)
            temporary = None
        except OSError:
            raise WorkflowError('BOOTSTRAP_UNAVAILABLE') from None
        finally:
            if temporary is not None:
                Path(temporary).unlink(missing_ok=True)

    def ensure_bootstrap(self):
        with self._tx() as db:
            if db.execute('SELECT count(*) FROM app_accounts').fetchone()[0]:
                self.bootstrap_path.unlink(missing_ok=True)
                return None
            now = self.clock()
            row = db.execute('SELECT * FROM app_bootstrap WHERE singleton=1').fetchone()
            existing = self._read_bootstrap()
            if (row and row['consumed_at'] is None and row['expires_at'] > now
                    and existing and hmac.compare_digest(_digest(existing), row['token_hash'])):
                return self.bootstrap_path
            token = secrets.token_urlsafe(48)
            self._write_bootstrap(token)
            db.execute('''INSERT INTO app_bootstrap VALUES(1,?,?,NULL)
                ON CONFLICT(singleton) DO UPDATE SET token_hash=excluded.token_hash,
                expires_at=excluded.expires_at,consumed_at=NULL''', (_digest(token), now + BOOTSTRAP_SECONDS))
            return self.bootstrap_path

    @staticmethod
    def _account(value, role):
        if type(value) is not dict or set(value) != {'username', 'display_name', 'password'}:
            raise WorkflowError('INVALID_ACCOUNT')
        username, display, password = value['username'], value['display_name'], value['password']
        if type(username) is not str or not _USERNAME.fullmatch(username.strip().lower()):
            raise WorkflowError('INVALID_ACCOUNT')
        if (type(display) is not str or not display.strip() or len(display) > 80
                or any(ord(char) < 32 for char in display)):
            raise WorkflowError('INVALID_ACCOUNT')
        if type(password) is not str or not 12 <= len(password) <= 256 or '\x00' in password:
            raise WorkflowError('INVALID_PASSWORD')
        salt = secrets.token_bytes(16)
        return ('user-' + secrets.token_urlsafe(24), username.strip().lower(), display.strip(), role,
                salt, _password_hash(password, salt), _HASH_VERSION, 1)

    def setup(self, token, finance, engineer):
        with self._tx() as db:
            if db.execute('SELECT count(*) FROM app_accounts').fetchone()[0]:
                raise WorkflowError('SETUP_COMPLETE')
            row = db.execute('SELECT * FROM app_bootstrap WHERE singleton=1').fetchone()
            now = self.clock()
            if (type(token) is not str or not _TOKEN.fullmatch(token) or not row
                    or row['consumed_at'] is not None or row['expires_at'] <= now
                    or not hmac.compare_digest(row['token_hash'], _digest(token))):
                raise WorkflowError('SETUP_TOKEN_INVALID')
            accounts = [self._account(finance, 'finance'), self._account(engineer, 'engineer')]
            if accounts[0][1] == accounts[1][1]:
                raise WorkflowError('INVALID_ACCOUNT')
            db.executemany('INSERT INTO app_accounts VALUES(?,?,?,?,?,?,?,?,?)',
                           [(*account, now) for account in accounts])
            db.execute('UPDATE app_bootstrap SET consumed_at=? WHERE singleton=1', (now,))
            self.bootstrap_path.unlink(missing_ok=True)
            return {'setup_complete': True}

    def login(self, username, password):
        if (type(username) is not str or not _USERNAME.fullmatch(username.strip().lower())
                or type(password) is not str or len(password) > 256 or '\x00' in password):
            raise WorkflowError('INVALID_CREDENTIALS')
        username = username.strip().lower()
        failure = None
        result = None
        with self._tx() as db:
            now = self.clock()
            attempt = db.execute('SELECT * FROM app_login_attempts WHERE username=?', (username,)).fetchone()
            if attempt and attempt['locked_until'] > now:
                raise WorkflowError('AUTH_RATE_LIMITED')
            account = db.execute('SELECT * FROM app_accounts WHERE username=? AND active=1', (username,)).fetchone()
            salt = bytes(account['password_salt']) if account else b'local-dummy-salt'
            hashed = _password_hash(password, salt)
            expected = bytes(account['password_hash']) if account else bytes(64)
            valid = bool(account and account['password_version'] == _HASH_VERSION and hmac.compare_digest(hashed, expected))
            if not valid:
                fresh = not attempt or now - attempt['window_start'] >= 300
                failures = 1 if fresh else attempt['failures'] + 1
                window = now if fresh else attempt['window_start']
                db.execute('''INSERT INTO app_login_attempts VALUES(?,?,?,?)
                    ON CONFLICT(username) DO UPDATE SET failures=excluded.failures,
                    window_start=excluded.window_start,locked_until=excluded.locked_until''',
                           (username, failures, window, now + 300 if failures >= 5 else 0))
                failure = 'INVALID_CREDENTIALS'
            else:
                db.execute('DELETE FROM app_login_attempts WHERE username=?', (username,))
                result = self._issue_session(db, account, now)
        if failure:
            raise WorkflowError(failure)
        return result

    @staticmethod
    def _issue_session(db, account, now):
        token, csrf = secrets.token_urlsafe(48), secrets.token_urlsafe(32)
        db.execute('INSERT INTO app_sessions VALUES(?,?,?,?,?,NULL)',
                   (_digest(token), account['actor_id'], csrf, now, now + SESSION_SECONDS))
        return token, AppUser(account['actor_id'], account['username'], account['display_name'], account['role']), csrf

    def demo_login_available(self):
        with self._tx() as db:
            return db.execute("SELECT count(*) FROM app_accounts WHERE active=1 AND role IN ('finance','engineer')").fetchone()[0] == 2

    def demo_login(self, role):
        if type(role) is not str or role not in ('finance', 'engineer'):
            raise WorkflowError('INVALID_DEMO_ROLE')
        with self._tx() as db:
            account = db.execute('SELECT * FROM app_accounts WHERE role=? AND active=1', (role,)).fetchone()
            if account is None:
                raise WorkflowError('DEMO_LOGIN_UNAVAILABLE')
            return self._issue_session(db, account, self.clock())

    def resolve(self, token):
        if type(token) is not str or not _TOKEN.fullmatch(token):
            raise WorkflowError('AUTHENTICATION_REQUIRED')
        with self._tx() as db:
            row = db.execute('''SELECT a.actor_id,a.username,a.display_name,a.role,s.csrf_token
                FROM app_sessions s JOIN app_accounts a ON a.actor_id=s.actor_id
                WHERE s.token_hash=? AND s.revoked_at IS NULL AND s.expires_at>? AND a.active=1''',
                             (_digest(token), self.clock())).fetchone()
            if row is None:
                raise WorkflowError('AUTHENTICATION_REQUIRED')
            return AppUser(row['actor_id'], row['username'], row['display_name'], row['role']), row['csrf_token']

    def revoke(self, token):
        if type(token) is str and _TOKEN.fullmatch(token):
            with self._tx() as db:
                db.execute('UPDATE app_sessions SET revoked_at=? WHERE token_hash=? AND revoked_at IS NULL',
                           (self.clock(), _digest(token)))
