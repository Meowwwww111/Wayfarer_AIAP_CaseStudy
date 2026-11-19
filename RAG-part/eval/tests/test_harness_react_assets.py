"""The React build shares the harness origin without exposing workspace files."""
from http.client import HTTPConnection
import json
from pathlib import Path
import re
import tempfile
import threading
import unittest

from poc.wayfarer_workflow.harness_dashboard import make_harness_server


class HarnessReactAssetsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.frontend = self.root / 'dist'
        self.assets = self.frontend / 'assets'
        self.assets.mkdir(parents=True)
        (self.frontend / 'index.html').write_text(
            '<!doctype html><meta name="csrf-token" content="__CSRF_TOKEN__">'
            '<div id="root">React fixture</div>'
            '<script type="module" src="/assets/index-a1b2.js"></script>',
            encoding='utf-8',
        )
        (self.assets / 'index-a1b2.js').write_bytes(b'export const ready = true;')

    def start_server(self, frontend=None):
        try:
            server = make_harness_server(
                self.root / 'state.sqlite', port=0,
                frontend_dir=self.frontend if frontend is None else frontend,
            )
        except TypeError as error:
            self.fail(f'The harness must support an isolated frontend build directory: {error}')
        thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.01}, daemon=True)
        thread.start()

        def stop():
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

        self.addCleanup(stop)
        return server

    def request(self, server, path, *, method='GET', body=None, headers=None):
        values = {'Host': f'127.0.0.1:{server.server_port}'}
        if body is not None:
            values['Content-Type'] = 'application/json'
        values.update(headers or {})
        connection = HTTPConnection('127.0.0.1', server.server_port, timeout=5)
        try:
            connection.request(method, path, body=None if body is None else json.dumps(body), headers=values)
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def test_build_index_replaces_csrf_placeholder_and_disallows_inline_scripts(self):
        server = self.start_server()
        status, headers, page = self.request(server, '/')
        self.assertEqual(status, 200)
        self.assertEqual(headers['Content-Type'], 'text/html; charset=utf-8')
        self.assertIn(b'<div id="root">React fixture</div>', page)
        self.assertNotIn(b'__CSRF_TOKEN__', page)
        token = re.search(rb'name="csrf-token" content="([^"]+)"', page)[1]
        self.assertGreater(len(token), 32)
        directives = dict(
            (parts[0], parts[1:]) for item in headers['Content-Security-Policy'].split(';')
            if (parts := item.strip().split())
        )
        self.assertEqual(directives['script-src'], ["'self'"])
        self.assertEqual(directives['connect-src'], ["'self'"])
        self.assertEqual(directives['font-src'], ["'self'"])
        self.assertEqual(headers['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(headers['Cache-Control'], 'no-store')
        self.assertEqual(server.server_address[0], '127.0.0.1')

    def test_allowlisted_assets_are_served_with_exact_mime_and_bytes(self):
        assets = (
            ('index-a1b2.js', b'export const ready = true;', 'text/javascript; charset=utf-8'),
            ('index-a1b2.css', b'body { color: #123; }', 'text/css; charset=utf-8'),
            ('inter-a1b2.woff2', b'woff2 fixture', 'font/woff2'),
            ('inter-a1b2.woff', b'woff fixture', 'font/woff'),
            ('inter-a1b2.ttf', b'ttf fixture', 'font/ttf'),
            ('inter-a1b2.otf', b'otf fixture', 'font/otf'),
            ('logo-a1b2.png', b'png fixture', 'image/png'),
            ('icons/logo-a1b2.svg', b'<svg xmlns="http://www.w3.org/2000/svg"/>', 'image/svg+xml'),
        )
        for name, data, _ in assets:
            target = self.assets / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        server = self.start_server()
        for name, data, kind in assets:
            with self.subTest(asset=name):
                status, headers, actual = self.request(server, '/assets/' + name)
                self.assertEqual(status, 200)
                self.assertEqual(headers['Content-Type'], kind)
                self.assertEqual(actual, data)
                self.assertEqual(headers['X-Content-Type-Options'], 'nosniff')

    def test_private_source_unknown_types_and_noncanonical_paths_are_not_served(self):
        (self.frontend / 'private.js').write_bytes(b'PRIVATE_SENTINEL')
        for name in ('.hidden.js', 'settings.env', 'index-a1b2.js.map', 'source.ts', 'page.html'):
            (self.assets / name).write_bytes(b'PRIVATE_SENTINEL')
        server = self.start_server()
        paths = (
            '/.env', '/index.html', '/private.js', '/src/main.tsx',
            '/assets/.hidden.js', '/assets/settings.env', '/assets/index-a1b2.js.map',
            '/assets/source.ts', '/assets/page.html', '/assets/', '/assets/missing.js',
            '/assets/../private.js', '/assets/%2e%2e/private.js',
            '/assets/%252e%252e/private.js', '/assets/sub/../index-a1b2.js',
            '/assets//index-a1b2.js', '/assets/%69ndex-a1b2.js',
            '/assets/%2f../private.js', '/assets/..%5cprivate.js',
            '/assets/index-a1b2.js%00', '/assets\\index-a1b2.js',
        )
        for path in paths:
            with self.subTest(path=path):
                status, _, body = self.request(server, path)
                self.assertEqual(status, 404)
                self.assertEqual(json.loads(body), {'error': 'NOT_FOUND'})

    def test_symlinked_assets_and_asset_directories_are_not_served(self):
        private = self.root / 'private.js'
        private.write_bytes(b'PRIVATE_SENTINEL')
        (self.assets / 'outside-a1b2.js').symlink_to(private)
        (self.assets / 'alias-a1b2.js').symlink_to(self.assets / 'index-a1b2.js')
        outside = self.root / 'outside'
        outside.mkdir()
        (outside / 'private.js').write_bytes(b'PRIVATE_SENTINEL')
        (self.assets / 'linked').symlink_to(outside, target_is_directory=True)
        server = self.start_server()
        for path in ('/assets/outside-a1b2.js', '/assets/alias-a1b2.js', '/assets/linked/private.js'):
            with self.subTest(path=path):
                self.assertEqual(self.request(server, path)[0], 404)

    def test_symlinked_assets_root_is_not_served(self):
        self.assets.rename(self.frontend / 'real-assets')
        self.assets.symlink_to(self.frontend / 'real-assets', target_is_directory=True)
        server = self.start_server()
        self.assertEqual(self.request(server, '/assets/index-a1b2.js')[0], 404)

    def test_missing_build_uses_legacy_page_without_exposing_partial_assets(self):
        (self.frontend / 'index.html').unlink()
        server = self.start_server()
        status, headers, page = self.request(server, '/')
        self.assertEqual(status, 200)
        self.assertIn(b'id="snapshotMembers"', page)
        self.assertNotIn(b'__CSRF_TOKEN__', page)
        self.assertIn("script-src 'self' 'unsafe-inline'", headers['Content-Security-Policy'])
        self.assertEqual(self.request(server, '/assets/index-a1b2.js')[0], 404)

    def test_missing_frontend_directory_uses_legacy_page(self):
        server = self.start_server(self.root / 'not-built')
        self.assertIn(b'id="snapshotMembers"', self.request(server, '/')[2])

    def test_symlinked_build_index_uses_legacy_page(self):
        (self.frontend / 'index.html').rename(self.root / 'private-index.html')
        (self.frontend / 'index.html').symlink_to(self.root / 'private-index.html')
        server = self.start_server()
        self.assertIn(b'id="snapshotMembers"', self.request(server, '/')[2])
        self.assertEqual(self.request(server, '/assets/index-a1b2.js')[0], 404)

    def test_react_page_and_assets_preserve_host_origin_csrf_and_session_guards(self):
        server = self.start_server()
        for path in ('/', '/assets/index-a1b2.js', '/api/harness/profiles'):
            for headers in ({'Host': 'untrusted.example'}, {'Origin': 'https://untrusted.example'}):
                with self.subTest(path=path, headers=headers):
                    self.assertEqual(self.request(server, path, headers=headers)[0], 403)
        status, _, body = self.request(server, '/api/harness/queue')
        self.assertEqual(status, 401)
        self.assertEqual(json.loads(body), {'error': 'AUTHENTICATION_REQUIRED'})
        body = {'profile_id': 'finance'}
        self.assertEqual(self.request(server, '/api/harness/session', method='POST', body=body)[0], 403)
        page = self.request(server, '/')[2]
        csrf = re.search(rb'name="csrf-token" content="([^"]+)"', page)[1].decode()
        for denied in ({'Origin': 'https://untrusted.example'}, {'Host': 'untrusted.example'}):
            headers = {'X-Wayfarer-Token': csrf, **denied}
            self.assertEqual(self.request(server, '/api/harness/session', method='POST', body=body, headers=headers)[0], 403)
        status, headers, result = self.request(
            server, '/api/harness/session', method='POST', body=body,
            headers={'X-Wayfarer-Token': csrf},
        )
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(result)['actor_id'], 'demo-finance')
        self.assertIn('HttpOnly', headers['Set-Cookie'])
        self.assertIn('SameSite=Strict', headers['Set-Cookie'])
        status, _, result = self.request(
            server, '/api/harness/session', headers={'Cookie': headers['Set-Cookie'].split(';', 1)[0]},
        )
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(result)['actor_id'], 'demo-finance')


if __name__ == '__main__':
    unittest.main()
