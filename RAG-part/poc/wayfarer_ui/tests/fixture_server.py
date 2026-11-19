"""Serve only a disposable, trusted fictional pack for the browser checks.

No CLI admission, user database, original source archive, environment file, or
provider is involved. Each invocation owns and removes its own SQLite database.
"""
import json
from pathlib import Path
import signal
import sys
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from eval.fixtures.harness_example import trusted_pack_fixture
from poc.wayfarer_workflow.authority import PackAuthority
from poc.wayfarer_workflow.harness import FinanceHarness
from poc.wayfarer_workflow.harness_dashboard import make_harness_server
from poc.wayfarer_workflow.identity import Principal
from poc.wayfarer_workflow.runner import build_batch


def main():
    frontend = ROOT / 'poc' / 'wayfarer_ui' / 'dist'
    if not (frontend / 'index.html').is_file():
        raise SystemExit('Build the React workspace with npm run build before browser checks.')
    with tempfile.TemporaryDirectory(prefix='wayfarer-ui-check-') as directory:
        root = Path(directory)
        pack = trusted_pack_fixture()
        service = FinanceHarness(root / 'harness.sqlite', PackAuthority(pack))
        principal = Principal('browser-fixture-loader', 'Browser fixture loader', frozenset({'intake'}))
        service.import_batch(build_batch(pack), principal, 'browser-fixture-import')
        server = make_harness_server(service.path, port=0, export_dir=root / 'exports', frontend_dir=frontend)
        stopped = threading.Event()
        for signum in (signal.SIGTERM, signal.SIGINT):
            signal.signal(signum, lambda *_: stopped.set())
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        print(json.dumps({'url': f'http://127.0.0.1:{server.server_port}'}), flush=True)
        try:
            stopped.wait()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == '__main__':
    main()
