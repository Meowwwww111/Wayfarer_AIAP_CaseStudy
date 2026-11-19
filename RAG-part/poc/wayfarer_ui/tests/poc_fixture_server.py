"""Disposable real connected application for browser acceptance; no providers."""
from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
import signal
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from poc.wayfarer_poc.application import Application
from poc.wayfarer_poc.auth import LocalAccounts
from poc.wayfarer_poc.http import POCServer
from poc.wayfarer_poc.seed import fictional_pack
from poc.wayfarer_workflow.store import fingerprint
from poc.wayfarer_workflow.pack import _pdf
from pypdf import PdfReader, PdfWriter
from eval.tests.test_workflow_pack import pdf_lines
from eval.fixtures.pdf_factory import synthetic_fax_pdf


def main():
    def stop(*_args):
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, stop)
    with tempfile.TemporaryDirectory(prefix='wayfarer-poc-browser-') as directory:
        state = Path(directory) / 'poc.sqlite'
        app = Application(state)
        pack = fictional_pack(400)
        first = pack['claims'][0]
        for page in range(2, 5):
            first['sections'].append({'document': f'claims/{first["claim_id"]}/claim.pdf', 'page': page,
                'kind': 'claim', 'text': '\n'.join(f'Fictional supporting record {line}; page {page}. This reading fixture adds no claim facts.' for line in range(1, 31))})
        original_claim = pack['claims'][1]
        originals = {}
        for section in original_claim['sections']:
            if section['kind'] not in ('claim', 'rooming', 'boarding'):
                continue
            data = synthetic_fax_pdf() if section['kind'] == 'boarding' else pdf_lines(section['text'].splitlines())
            if section['kind'] == 'claim':
                writer = PdfWriter()
                for raw in (data, pdf_lines(['Fictional original supporting page.', 'This page is available only in the original PDF.'])):
                    writer.add_page(PdfReader(BytesIO(raw)).pages[0])
                output = BytesIO(); writer.write(output); data = output.getvalue()
            originals[section['document']] = data
            section['text'] = _pdf(data, section['document'])['text']
            for citation in original_claim['citations']:
                if citation['document'] == section['document']:
                    citation['quote'] = section['text'].strip()
        pack['metadata']['source_sha256'] = fingerprint(pack['claims'])
        now = datetime.now(timezone.utc)
        metadata = {c['claim_id']: {'destination': 'Fictional Japan' if i == 0 else 'Fictional tour',
                                  'received_at': (now - timedelta(minutes=i)).isoformat()} for i, c in enumerate(pack['claims'])}
        admitted = app.admit_pack(pack, metadata=metadata, offline_fixture=True)
        app.attach_originals(admitted['run_id'], original_claim['claim_id'], originals)
        accounts = LocalAccounts(state)
        token_path = accounts.ensure_bootstrap()
        server = POCServer(('127.0.0.1', 0), app, accounts, ROOT / 'poc/output/poc-web', demo_login='--demo-login' in sys.argv)
        # Only the private file path is passed to the local test process.
        print(json.dumps({'url': f'http://127.0.0.1:{server.server_port}/', 'bootstrap_path': str(token_path), 'state': str(state)}), flush=True)
        server.serve_forever()


if __name__ == '__main__':
    main()
