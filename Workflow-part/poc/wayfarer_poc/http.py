"""Loopback-only same-origin adapter for the connected React application."""
from functools import partial
from http.cookies import SimpleCookie, CookieError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import html
import json
import mimetypes
from pathlib import Path
import re
import secrets
from urllib.parse import parse_qs, unquote, urlsplit

from poc.wayfarer_workflow.store import WorkflowError, canonical

COOKIE = 'wayfarer_poc_session'
MAX_BODY = 2_000_000
LOCAL_HOST = re.compile(r'(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?\Z')


class POCServer(ThreadingHTTPServer):
    daemon_threads = True
    def __init__(self, address, application, accounts, web_root, *, demo_login=False):
        if address[0] != '127.0.0.1':
            raise ValueError('LOCAL_HOST_REQUIRED')
        self.application, self.accounts = application, accounts
        self.demo_login = demo_login
        self.web_root = Path(web_root).resolve()
        self.anonymous_csrf = secrets.token_urlsafe(32)
        super().__init__(address, POCHandler)


class POCHandler(BaseHTTPRequestHandler):
    server_version = 'WayfarerPoC'
    def log_message(self, *_args):
        pass

    def _host(self):
        hosts = self.headers.get_all('Host', [])
        if len(hosts) != 1 or not LOCAL_HOST.fullmatch(hosts[0]):
            raise WorkflowError('LOCAL_HOST_REQUIRED')
        port = hosts[0].partition(':')[2]
        if port and not 1 <= int(port) <= 65535:
            raise WorkflowError('LOCAL_HOST_REQUIRED')
        return hosts[0]

    def _cookie(self):
        try:
            cookies = SimpleCookie(self.headers.get('Cookie', ''))
            return cookies[COOKIE].value if COOKIE in cookies else ''
        except CookieError:
            return ''

    def _user(self):
        return self.server.accounts.resolve(self._cookie())

    def _send(self, data, status=200, mime='application/json; charset=utf-8', cookie=None):
        if not isinstance(data, bytes):
            data = canonical(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; worker-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'self'; form-action 'self'")
        if cookie is not None:
            self.send_header('Set-Cookie', cookie)
        if mime.startswith('application/vnd.openxmlformats'):
            self.send_header('Content-Disposition', 'attachment; filename="' + ('HISTORICAL-DO-NOT-IMPORT.xlsx' if 'payment-run-history' in self.path else 'wayfarer-accounting.xlsx') + '"')
        if mime == 'application/pdf':
            self.send_header('Content-Disposition', 'inline; filename="source-document.pdf"')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(data)

    def _error(self, error):
        code = str(error) if isinstance(error, WorkflowError) else 'INTERNAL_ERROR'
        if not re.fullmatch('[A-Z][A-Z0-9_]{1,80}', code):
            code = 'INTERNAL_ERROR'
        status = 401 if code == 'AUTHENTICATION_REQUIRED' else 403 if code in ('PERMISSION_DENIED', 'CSRF_INVALID', 'LOCAL_HOST_REQUIRED', 'INVALID_ORIGIN', 'DEMO_LOGIN_DISABLED') else 404 if code.endswith('_NOT_FOUND') else 500 if code in ('STATE_UNAVAILABLE', 'INTERNAL_ERROR') else 409
        self._send({'error': code}, status)

    def _session_payload(self, user, csrf):
        return {'user': user.public() if user else None, 'csrf_token': csrf,
                'setup_required': self.server.accounts.setup_required(),
                'payment_workflow': self.server.application.payment_workflow,
                'demo_login_available': self.server.demo_login and self.server.accounts.demo_login_available()}

    def do_GET(self):
        try:
            self._host()
            parsed = urlsplit(self.path)
            if parsed.scheme or parsed.netloc:
                raise WorkflowError('INVALID_REQUEST')
            if parsed.path.startswith('/api/poc/'):
                self._get_api(parsed)
            else:
                self._asset(parsed.path)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as error:
            self._error(error)

    def _get_api(self, parsed):
        name = parsed.path.removeprefix('/api/poc/')
        query = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=20)
        if any(len(v) != 1 for v in query.values()):
            raise WorkflowError('INVALID_REQUEST')
        q = {k: v[0] for k, v in query.items()}
        if name == 'session':
            try:
                user, csrf = self._user()
            except WorkflowError as error:
                if str(error) != 'AUTHENTICATION_REQUIRED':
                    raise
                user, csrf = None, self.server.anonymous_csrf
            return self._send(self._session_payload(user, csrf))
        user, _ = self._user()
        app = self.server.application
        if name == 'intake':
            from .common import require_role
            require_role(user, 'engineer')
            worker = getattr(app, 'intake_worker', None)
            return self._send(worker.status() if worker else {'enabled': False, 'session': 'live-demo',
                'worker': {'running': False, 'scanning': False}, 'sources': [], 'submissions': [],
                'counts': dict.fromkeys(('received', 'processing', 'review', 'held', 'failed', 'waiting'), 0)})
        if name == 'payment-run-history':
            return self._send(app.payment_run_history(user, q.get('run_id'), q.get('kind'), q.get('digest')), mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        if name == 'payment-run-file':
            return self._send(app.payment_run_file(user, q.get('run_id'), q.get('kind'), q.get('digest')), mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        if name == 'export' and app.payment_workflow:
            raise WorkflowError('USE_PAYMENT_WORKSPACE')
        if name == 'export':
            return self._send(app.export_artifact(user, q.get('batch_id'), q.get('digest')), mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        if name == 'document-file':
            return self._send(app.document_file(user, q.get('document_id'), q.get('expected_digest')), mime='application/pdf')
        if name == 'maintenance-document':
            return self._send(app.maintenance_document(user, q.get('claim_id'), q.get('document_id')), mime='application/pdf')
        routes = {
            'payments': lambda: app.payments_view(user),
            'maintenance': lambda: app.maintenance_overview(user),
            'maintenance-case': lambda: app.maintenance_case(user, q.get('claim_id'), q.get('job_id')),
            'queue': lambda: app.queue_view(user, q.get('run_id')),
            'claim': lambda: app.claim_view(user, q.get('run_id'), q.get('claim_id')),
            'documents': lambda: app.document_manifest(user, q.get('run_id'), q.get('claim_id'), q.get('expected_revision')),
            'document': lambda: app.document_content(user, q.get('document_id'), q.get('expected_digest')),
            'timeline': lambda: app.timeline(user, q.get('run_id'), q.get('claim_id')),
            'operation': lambda: app.operation_view(user, q.get('operation_key')),
            'flags': lambda: app.list_flags(user, q),
            'flag': lambda: app.flag_detail(user, q.get('flag_id')),
            'preferences': lambda: app.preferences(user),
            'draft': lambda: app.draft(user, q.get('kind'), q.get('scope')),
            'engineering': lambda: app.engineering_overview(user),
            'engineering-panel': lambda: app.engineering_panel(user, q.get('panel'), {k: v for k, v in q.items() if k != 'panel'}),
            'jobs': lambda: app.list_jobs(user, q),
            'job': lambda: app.job_detail(user, q.get('job_id')),
        }
        if name not in routes:
            raise WorkflowError('ROUTE_NOT_FOUND')
        self._send(routes[name]())

    def do_POST(self):
        try:
            host = self._host()
            if self.headers.get_all('Origin', []) != ['http://' + host]:
                raise WorkflowError('INVALID_ORIGIN')
            if self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length', [])) != 1:
                raise WorkflowError('INVALID_REQUEST')
            try:
                length = int(self.headers.get('Content-Length', '0'))
            except ValueError:
                raise WorkflowError('INVALID_REQUEST') from None
            if not 1 <= length <= MAX_BODY or self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                raise WorkflowError('INVALID_REQUEST')
            def pairs(items):
                value = {}
                for key, item in items:
                    if key in value:
                        raise WorkflowError('INVALID_REQUEST')
                    value[key] = item
                return value
            try:
                body = json.loads(self.rfile.read(length), object_pairs_hook=pairs,
                                  parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
            except (ValueError, UnicodeError, RecursionError):
                raise WorkflowError('INVALID_REQUEST') from None
            if type(body) is not dict:
                raise WorkflowError('INVALID_REQUEST')
            parsed = urlsplit(self.path)
            if parsed.query or not parsed.path.startswith('/api/poc/'):
                raise WorkflowError('ROUTE_NOT_FOUND')
            name = parsed.path.removeprefix('/api/poc/')
            user = None
            try:
                user, csrf = self._user()
            except WorkflowError as error:
                if str(error) != 'AUTHENTICATION_REQUIRED':
                    raise
                csrf = self.server.anonymous_csrf
            if self.headers.get_all('X-CSRF-Token', []) != [csrf]:
                raise WorkflowError('CSRF_INVALID')
            if name == 'setup':
                return self._send(self.server.accounts.setup(body.get('setup_token'), body.get('finance'), body.get('engineer')))
            if name in ('login', 'demo-login'):
                if name == 'demo-login':
                    if not self.server.demo_login:
                        raise WorkflowError('DEMO_LOGIN_DISABLED')
                    if set(body) != {'role'}:
                        raise WorkflowError('INVALID_REQUEST')
                    cookie, user, csrf = self.server.accounts.demo_login(body['role'])
                else:
                    cookie, user, csrf = self.server.accounts.login(body.get('username'), body.get('password'))
                self.server.accounts.revoke(self._cookie())
                return self._send(self._session_payload(user, csrf), cookie=f'{COOKIE}={cookie}; Path=/; HttpOnly; SameSite=Strict; Max-Age=43200')
            if user is None:
                raise WorkflowError('AUTHENTICATION_REQUIRED')
            if name == 'logout':
                self.server.accounts.revoke(self._cookie())
                return self._send({'signed_out': True}, cookie=f'{COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0')
            app = self.server.application
            if app.payment_workflow and name in ('review-prepare', 'review-decision', 'export-selection', 'operation-recover'):
                raise WorkflowError('USE_PAYMENT_WORKSPACE')
            if name == 'payment-run-export':
                return self._send(app.export_payment_run(user, body), mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
            if name == 'export-selection':
                return self._send(app.export_selection(user, body), mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
            if name == 'intake/poll':
                from .common import require_role
                require_role(user, 'engineer')
                worker = getattr(app, 'intake_worker', None)
                if worker is None:
                    raise WorkflowError('INTAKE_NOT_ENABLED')
                if body:
                    raise WorkflowError('INVALID_REQUEST')
                return self._send(worker.request_poll())
            routes = {'settlement-approve': app.approve_settlement, 'accounting-confirm': app.record_accounting,
                      'payment-run-create': app.create_payment_run, 'payment-run-issue': app.issue_payment_run, 'review-prepare': app.prepare_review, 'review-decision': app.review_decision,
                      'return': app.return_review, 'validate': app.validate_review,
                      'candidate-adopt': app.adopt_candidate, 'operation-recover': app.recover_operation,
                      'flag': app.create_flag, 'flag-transition': app.transition_flag,
                      'flag-candidate': app.queue_flag_candidate, 'preferences': app.save_preferences,
                      'draft': app.save_draft, 'job': app.run_job, 'dataset': app.register_dataset,
                      'maintenance/seed': app.maintenance_seed, 'maintenance/flag': app.maintenance_flag,
                      'maintenance/candidate': app.maintenance_candidate, 'maintenance/evaluate': app.maintenance_evaluate,
                      'maintenance/activate': app.maintenance_activate, 'maintenance/rollback': app.maintenance_rollback,
                      'maintenance/reset': app.maintenance_reset}
            if name not in routes:
                raise WorkflowError('ROUTE_NOT_FOUND')
            self._send(routes[name](user, body))
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as error:
            self._error(error)

    def _asset(self, raw):
        decoded = unquote(raw)
        if decoded != raw or '\\' in decoded or '\x00' in decoded or any(part in ('.', '..') for part in decoded.split('/')):
            raise WorkflowError('ASSET_NOT_FOUND')
        relative = 'index.html' if decoded == '/' else decoded.lstrip('/')
        if relative != 'index.html' and not re.fullmatch(r'assets/[A-Za-z0-9][A-Za-z0-9_.-]*\.(?:m?js|css|woff2?|svg|png|jpe?g|webp|ico)', relative):
            raise WorkflowError('ASSET_NOT_FOUND')
        path = self.server.web_root
        for segment in relative.split('/'):
            path = path / segment
            if path.is_symlink():
                raise WorkflowError('ASSET_NOT_FOUND')
        if not path.is_file() or not path.resolve().is_relative_to(self.server.web_root):
            raise WorkflowError('ASSET_NOT_FOUND')
        data = path.read_bytes()
        if relative == 'index.html':
            content = data.decode()
            token = html.escape(self.server.anonymous_csrf, quote=True)
            content = content.replace('<head>', f'<head><meta name="csrf-token" content="{token}">', 1)
            data = content.encode()
        self._send(data, mime='text/javascript' if path.suffix == '.mjs' else mimetypes.guess_type(path.name)[0] or 'application/octet-stream')
