"""Loopback HTTP adapter for the fictional, role-aware Finance harness."""
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import json
from pathlib import Path
import re
import secrets
from urllib.parse import parse_qs, urlsplit

from .harness import FinanceHarness
from .identity import DemoSessions
from .store import WorkflowError


COOKIE_NAME = 'wayfarer_demo_session'
IDENTITY_MODE = 'local demo identity; no production authentication'
MAX_BODY = 32768
ASSET_TYPES = {
    '.js': 'text/javascript; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.woff': 'font/woff',
    '.woff2': 'font/woff2',
    '.ttf': 'font/ttf',
    '.otf': 'font/otf',
    '.png': 'image/png',
    '.svg': 'image/svg+xml',
}


def _frontend_file(root, relative):
    """Allow canonical build files, with no hidden segments or symlink hops."""
    if root.is_symlink():
        return None
    candidate = root
    for segment in relative.split('/'):
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', segment):
            return None
        candidate = candidate / segment
        if candidate.is_symlink():
            return None
    if candidate.is_file() and candidate.resolve().is_relative_to(root.resolve()):
        return candidate
    return None


def _pairs(values):
    result = {}
    for key, value in values:
        if key in result:
            raise ValueError('INVALID_REQUEST')
        result[key] = value
    return result


def _text(value):
    if not isinstance(value, str) or not value or len(value) > 512:
        raise ValueError('INVALID_REQUEST')
    return value


def make_harness_server(state, *, port=8765, export_dir=None, frontend_dir=None):
    """Serve a built React workspace, or the legacy page when no build exists.

    The frontend is selected at startup from ``poc/wayfarer_ui/dist`` by default.
    Admission is performed by the CLI; all HTTP access remains loopback-only.
    """
    service = FinanceHarness(state)
    sessions = DemoSessions()
    exports = Path(export_dir) if export_dir is not None else Path(state).parent / 'harness-exports'
    csrf = secrets.token_urlsafe(32)
    frontend = (Path(frontend_dir) if frontend_dir is not None else
                Path(__file__).parent.parent / 'wayfarer_ui' / 'dist').absolute()
    index = _frontend_file(frontend, 'index.html')
    template = (index if index is not None else Path(__file__).with_name('harness.html')).read_text(encoding='utf-8')
    script_policy = "script-src 'self'" + (" 'unsafe-inline'" if index is None else '')
    # Radix's accessible dialogs add scroll-lock styles at runtime.
    content_policy = ("default-src 'self'; connect-src 'self'; " + script_policy +
                      "; style-src 'self' 'unsafe-inline'; font-src 'self'; frame-ancestors 'none'; "
                      "base-uri 'none'; form-action 'self'")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def _local(self):
            hosts = {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}
            origins = {'http://' + host for host in hosts}
            return self.headers.get('Host') in hosts and self.headers.get('Origin') in (None, *origins)

        def _send(self, status, data, kind='application/json; charset=utf-8', cookie=None):
            if not isinstance(data, bytes):
                data = json.dumps(data, ensure_ascii=True, allow_nan=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy', content_policy)
            if cookie is not None:
                self.send_header('Set-Cookie', f'{COOKIE_NAME}={cookie}; Path=/; HttpOnly; SameSite=Strict')
            if 'spreadsheetml' in kind:
                self.send_header('Content-Disposition', 'attachment; filename="wayfarer-approved-demo.xlsx"')
            self.end_headers()
            self.wfile.write(data)

        def _session_token(self):
            try:
                cookie = SimpleCookie()
                cookie.load(self.headers.get('Cookie', ''))
                return cookie[COOKIE_NAME].value if COOKIE_NAME in cookie else None
            except CookieError:
                return None

        def _principal(self):
            return sessions.resolve(self._session_token())

        def _identity(self, principal):
            return {'actor_id': principal.actor_id, 'display_name': principal.display_name,
                    'roles': sorted(principal.roles), 'is_human': principal.is_human,
                    'identity_mode': IDENTITY_MODE}

        def _error(self, error):
            if isinstance(error, WorkflowError):
                code = str(error)
                if not re.fullmatch(r'[A-Z][A-Z0-9_]{1,79}', code):
                    code = 'OPERATION_REJECTED'
                status = 401 if code == 'AUTHENTICATION_REQUIRED' else 403 if code in {
                    'PERMISSION_DENIED', 'SCOPE_DENIED', 'HUMAN_ACTION_REQUIRED'} else 409
                return self._send(status, {'error': code})
            if isinstance(error, (ValueError, KeyError, TypeError, RecursionError, UnicodeError)):
                return self._send(400, {'error': 'INVALID_REQUEST'})
            return self._send(500, {'error': 'INTERNAL_ERROR'})

        def _query(self, parsed, fields, required=()):
            if len(parsed.query) > 4096:
                raise ValueError('INVALID_REQUEST')
            query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True, max_num_fields=10)
            if set(query) - set(fields) or any(len(v) != 1 for v in query.values()):
                raise ValueError('INVALID_REQUEST')
            result = {k: _text(v[0]) for k, v in query.items()}
            if not set(required) <= set(result):
                raise ValueError('INVALID_REQUEST')
            return result

        def do_GET(self):
            if not self._local():
                return self._send(403, {'error': 'LOCAL_HOST_REQUIRED'})
            try:
                parsed = urlsplit(self.path)
                if parsed.path == '/' and not parsed.query:
                    return self._send(200, template.replace('__CSRF_TOKEN__', csrf).encode('utf-8'), 'text/html; charset=utf-8')
                if index is not None and parsed.path.startswith('/assets/') and not parsed.query:
                    relative = parsed.path.removeprefix('/')
                    asset = _frontend_file(frontend, relative)
                    kind = ASSET_TYPES.get(Path(relative).suffix)
                    if asset is not None and kind is not None:
                        return self._send(200, asset.read_bytes(), kind)
                    return self._send(404, {'error': 'NOT_FOUND'})
                route = parsed.path.removeprefix('/api/harness/')
                if not parsed.path.startswith('/api/harness/') or route not in {
                    'profiles', 'session', 'queue', 'claim', 'batch', 'audit', 'operation'}:
                    return self._send(404, {'error': 'NOT_FOUND'})
                if route == 'profiles':
                    self._query(parsed, ())
                    return self._send(200, sessions.profiles())
                principal = self._principal()
                if route == 'session':
                    self._query(parsed, ())
                    result = self._identity(principal)
                elif route == 'queue':
                    query = self._query(parsed, ('run_id',))
                    result = service.queue(principal, query.get('run_id'))
                elif route == 'claim':
                    query = self._query(parsed, ('run_id', 'claim_id'), ('run_id', 'claim_id'))
                    result = service.claim_detail(query['run_id'], query['claim_id'], principal)
                elif route == 'batch':
                    query = self._query(parsed, ('batch_id',), ('batch_id',))
                    result = service.get_batch(query['batch_id'], principal)
                elif route == 'audit':
                    query = self._query(parsed, ('run_id',))
                    result = service.audit(principal, query.get('run_id'))
                else:
                    query = self._query(parsed, ('operation_key',), ('operation_key',))
                    result = service.operation(query['operation_key'], principal)
                return self._send(200, result)
            except Exception as error:
                return self._error(error)

        def _body(self, required, optional=()):
            if self.headers.get_content_type() != 'application/json' or self.headers.get('Transfer-Encoding') is not None:
                raise ValueError('INVALID_REQUEST')
            length = self.headers.get('Content-Length', '')
            if not re.fullmatch(r'[0-9]{1,6}', length) or not 0 < int(length) <= MAX_BODY:
                raise ValueError('INVALID_REQUEST')
            body = json.loads(self.rfile.read(int(length)), object_pairs_hook=_pairs,
                              parse_constant=lambda _: (_ for _ in ()).throw(ValueError('INVALID_REQUEST')))
            if not isinstance(body, dict) or not set(required) <= set(body) or set(body) - set(required) - set(optional):
                raise ValueError('INVALID_REQUEST')
            return body

        def _download(self, path):
            path = Path(path).resolve()
            if not path.is_relative_to(exports.resolve()) or path.suffix != '.xlsx' or not path.is_file():
                raise WorkflowError('EXPORT_INTEGRITY')
            return self._send(200, path.read_bytes(), 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

        def do_POST(self):
            supplied = self.headers.get('X-Wayfarer-Token', '')
            if not self._local() or not hmac.compare_digest(supplied.encode('utf-8'), csrf.encode('utf-8')):
                return self._send(403, {'error': 'LOCAL_SESSION_REQUIRED'})
            fields = {
                'session': (('profile_id',), ()),
                'correct': (('run_id', 'claim_id', 'patch', 'expected_revision', 'operation_key', 'reason_code'), ()),
                'validate': (('run_id', 'claim_id', 'expected_revision', 'operation_key'), ()),
                'snapshot': (('run_id', 'claim_ids', 'expected_revisions', 'operation_key'), ()),
                'decision': (('batch_id', 'digest', 'decision', 'consent', 'operation_key'), ('reason_code',)),
                'export': (('batch_id', 'digest', 'operation_key'), ()),
                'recover': (('operation_key',), ()),
                'downstream': (('batch_id', 'event', 'evidence_ref', 'expected_digest', 'operation_key'), ()),
                'context': (('run_id', 'patch', 'operation_key'), ()),
            }
            try:
                parsed = urlsplit(self.path)
                route = parsed.path.removeprefix('/api/harness/')
                if parsed.query or not parsed.path.startswith('/api/harness/') or route not in fields:
                    return self._send(404, {'error': 'NOT_FOUND'})
                body = self._body(*fields[route])
                if route == 'session':
                    token = sessions.create(_text(body['profile_id']))
                    result = self._identity(sessions.resolve(token))
                    previous = self._session_token()
                    if previous:
                        sessions.revoke(previous)
                    return self._send(200, result, cookie=token)
                principal = self._principal()
                key = _text(body['operation_key'])
                if route == 'correct':
                    result = service.correct(body['run_id'], body['claim_id'], body['patch'], body['expected_revision'], principal, key, body['reason_code'])
                elif route == 'validate':
                    result = service.validate_revision(body['run_id'], body['claim_id'], body['expected_revision'], principal, key)
                elif route == 'snapshot':
                    result = service.create_batch(body['run_id'], body['claim_ids'], body['expected_revisions'], principal, key)
                elif route == 'decision':
                    result = service.decide(body['batch_id'], body['digest'], body['decision'], body['consent'], body.get('reason_code'), principal, key)
                elif route == 'export':
                    path = service.export(body['batch_id'], body['digest'], principal, key, exports)
                    return self._download(path)
                elif route == 'recover':
                    result = service.recover_export(key, principal, exports)
                elif route == 'downstream':
                    result = service.record_downstream(body['batch_id'], body['event'], body['evidence_ref'], body['expected_digest'], principal, key)
                else:
                    result = service.update_context(body['run_id'], body['patch'], principal, key)
                return self._send(200, result)
            except Exception as error:
                return self._error(error)

    return ThreadingHTTPServer(('127.0.0.1', port), Handler)


def serve(state, *, port=8765, export_dir=None):
    server = make_harness_server(state, port=port, export_dir=export_dir)
    print(json.dumps({'url': f'http://127.0.0.1:{server.server_port}', 'classification': 'fictional demonstration',
                      'identity': IDENTITY_MODE}), flush=True)
    try:
        server.serve_forever(poll_interval=0.2)
    finally:
        server.server_close()
