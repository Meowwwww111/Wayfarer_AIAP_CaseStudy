"""Loopback-only Finance demonstration; no real authentication or payment API."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import json
from pathlib import Path
import secrets
from urllib.parse import parse_qs, urlsplit

from .store import WorkflowError, WorkflowStore


def _pairs(values):
    result = {}
    for key, value in values:
        if key in result:
            raise ValueError()
        result[key] = value
    return result


def make_server(state, *, port=8765, export_dir=None):
    store = WorkflowStore(state)
    exports = Path(export_dir) if export_dir else Path(state).parent / 'exports'
    token = secrets.token_urlsafe(32)
    template = Path(__file__).with_name('dashboard.html').read_text()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def _host(self):
            return self.headers.get('Host') in {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}

        def _send(self, status, data, kind='application/json; charset=utf-8'):
            if not isinstance(data, bytes):
                data = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
            self.send_response(status)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
            if 'spreadsheetml' in kind:
                self.send_header('Content-Disposition', 'attachment; filename="wayfarer-approved-demo.xlsx"')
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if not self._host():
                return self._send(403, {'error': 'LOCAL_HOST_REQUIRED'})
            parsed = urlsplit(self.path)
            if parsed.path == '/':
                return self._send(200, template.replace('__CSRF_TOKEN__', token).encode(), 'text/html; charset=utf-8')
            if parsed.path not in ('/api/run', '/api/audit'):
                return self._send(404, {'error': 'NOT_FOUND'})
            try:
                run_id = parse_qs(parsed.query).get('run_id', [None])[0]
                if run_id is None:
                    runs = store.list_runs()
                    if not runs:
                        raise WorkflowError('RUN_NOT_FOUND')
                    run_id = runs[0]['run_id']
                result = store.get_run(run_id) if parsed.path == '/api/run' else store.history(run_id)
                return self._send(200, result)
            except (WorkflowError, ValueError, TypeError):
                return self._send(404, {'error': 'RUN_NOT_FOUND'})

        def do_POST(self):
            origin = self.headers.get('Origin')
            valid_origins = {f'http://127.0.0.1:{self.server.server_port}', f'http://localhost:{self.server.server_port}'}
            if (not self._host() or (origin is not None and origin not in valid_origins)
                    or not hmac.compare_digest(self.headers.get('X-Wayfarer-Token', '').encode('utf-8'), token.encode('utf-8'))):
                return self._send(403, {'error': 'LOCAL_SESSION_REQUIRED'})
            if self.path not in ('/api/approve', '/api/correct', '/api/export'):
                return self._send(404, {'error': 'NOT_FOUND'})
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 32768 or self.headers.get_content_type() != 'application/json':
                    raise ValueError()
                body = json.loads(self.rfile.read(length), object_pairs_hook=_pairs,
                                  parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
                if not isinstance(body, dict):
                    raise ValueError()
                run_id, digest = body['run_id'], body['fingerprint']
                if not isinstance(run_id, str) or not isinstance(digest, str):
                    raise ValueError()
                if self.path == '/api/approve':
                    result = store.approve(run_id, digest, body['actor'])
                elif self.path == '/api/correct':
                    result = store.correct(run_id, body['claim_id'], body['patch'], digest, body['actor'], body['reason'])
                else:
                    path = store.export(run_id, digest, exports)
                    return self._send(200, path.read_bytes(), 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
                return self._send(200, result)
            except WorkflowError as error:
                code = str(error)
                if not code.replace('_', '').isalnum() or len(code) > 80:
                    code = 'OPERATION_REJECTED'
                return self._send(409, {'error': code})
            except (ValueError, KeyError, TypeError, OSError, RecursionError):
                return self._send(400, {'error': 'INVALID_REQUEST'})

    return ThreadingHTTPServer(('127.0.0.1', port), Handler)


def serve(state, *, port=8765, export_dir=None):
    server = make_server(state, port=port, export_dir=export_dir)
    print(json.dumps({'url': f'http://127.0.0.1:{server.server_port}',
                      'classification': 'fictional demonstration', 'identity': 'local demo roles'}), flush=True)
    try:
        server.serve_forever(poll_interval=0.2)
    finally:
        server.server_close()
