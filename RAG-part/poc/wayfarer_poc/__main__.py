"""Run with python -m poc.wayfarer_poc --seed-demo --open."""
import argparse
import json
import os
from pathlib import Path
import subprocess

from .application import Application
from .auth import LocalAccounts
from .http import POCServer


def main():
    parser = argparse.ArgumentParser(description='Connected local Wayfarer PoC')
    parser.add_argument('--state', type=Path, help='Financial state; live intake defaults to its own separate database')
    parser.add_argument('--accounts-state', type=Path, help='Reuse existing local demo accounts without copying passwords')
    parser.add_argument('--demo-login', action='store_true', help='Enable quick sign-in using the existing local finance and engineer accounts for a demonstration')
    parser.add_argument('--web-root', type=Path, default=Path('poc/output/poc-web'))
    parser.add_argument('--port', type=int, default=8880)
    parser.add_argument('--seed-demo', action='store_true', help='Admit 400 fictional source claims into an empty state only')
    parser.add_argument('--data-pack', type=Path, help='Trusted fictional source ZIP admitted through the existing label-free loader')
    parser.add_argument('--original-data-pack', type=Path, help='Attach original PDFs from a trusted source pack to matching stored claims without changing financial state')
    parser.add_argument('--predictions', type=Path, help='Existing frozen provider predictions; independently checked against --data-pack, no provider calls')
    parser.add_argument('--live-intake', action='store_true', help='Watch the configured read-only demo sources and run authorized Azure extraction')
    parser.add_argument('--maintenance-live', action='store_true', help='Enable engineer-requested Azure evaluations of the twenty training demo cases')
    parser.add_argument('--maintenance-input-price', help='Reviewed USD per million input tokens for a labeled estimate')
    parser.add_argument('--maintenance-output-price', help='Reviewed USD per million output tokens for a labeled estimate')
    parser.add_argument('--maintenance-pricing-reference', help='Source/date for the configured token-price estimate')
    parser.add_argument('--env-file', type=Path, default=Path('.env'))
    parser.add_argument('--reference-pack', type=Path, help='Trusted policy/HR/assignment references only; incoming evidence is never loaded from here')
    parser.add_argument('--intake-interval', type=int, default=30)
    parser.add_argument('--open', action='store_true', help='Open the protected local setup/sign-in page using the workspace browser')
    args = parser.parse_args()
    if not (args.web_root / 'index.html').is_file():
        parser.error('Build the connected frontend first: npm --prefix poc/wayfarer_ui run poc:build')
    if args.seed_demo and args.data_pack or args.predictions and not args.data_pack:
        parser.error('Choose --seed-demo or --data-pack; --predictions requires --data-pack')
    if args.live_intake and (args.seed_demo or args.data_pack or args.predictions or args.original_data_pack):
        parser.error('Live intake uses only arriving claim documents; seed/import options cannot be combined')
    if args.original_data_pack and (args.seed_demo or args.data_pack):
        parser.error('Use --original-data-pack for existing stored claims; --data-pack already attaches its original PDFs')
    if args.original_data_pack and not args.original_data_pack.exists():
        parser.error('Original source pack does not exist')
    state = args.state or Path('poc/output/live-demo/poc.sqlite' if args.live_intake else 'poc/output/application/poc.sqlite')
    app = Application(state)
    prices = (args.maintenance_input_price, args.maintenance_output_price, args.maintenance_pricing_reference)
    if any(value is not None for value in prices):
        if not all(value is not None for value in prices):
            parser.error('Supply both maintenance token prices and their pricing reference together')
        app.configure_maintenance_pricing(*prices)
    if args.maintenance_live:
        from poc.wayfarer_ai.azure_provider import AzureConfig
        from .maintenance_execution import make_live_runner
        app.maintenance_live_runner = make_live_runner(AzureConfig.from_env(args.env_file))
    worker = None
    if args.live_intake:
        from poc.wayfarer_intake.config import load_env, DEMO_IDS
        from poc.wayfarer_intake.google import GoogleSources
        from poc.wayfarer_intake.normalize import References
        from poc.wayfarer_intake.worker import IntakeWorker
        from poc.wayfarer_workflow.pack import DEFAULT_PACK
        from poc.wayfarer_workflow.azure import AzureWorkflowExtractor
        from poc.wayfarer_ai.azure_provider import AzureConfig
        config = AzureConfig.from_env(args.env_file)
        app.configure_intake_session('live-demo', list(DEMO_IDS))
        sources = GoogleSources(load_env(args.env_file))
        references = References(args.reference_pack or DEFAULT_PACK)
        worker = IntakeWorker(app, sources, references,
            lambda: AzureWorkflowExtractor(config, allow_external=True, allow_unpriced=True),
            expected_ids=DEMO_IDS, interval=args.intake_interval)
    if args.data_pack:
        from poc.wayfarer_workflow.pack import load_pack
        predictions = None
        if args.predictions:
            with args.predictions.open('rb') as stream:
                raw = stream.read(16 * 1024 * 1024 + 1)
            if len(raw) > 16 * 1024 * 1024:
                parser.error('Predictions exceed the bounded local import size')
            def pairs(items):
                value = {}
                for key, item in items:
                    if key in value:
                        raise ValueError('INVALID_PREDICTIONS')
                    value[key] = item
                return value
            predictions = json.loads(raw, object_pairs_hook=pairs, parse_constant=lambda _: (_ for _ in ()).throw(ValueError('INVALID_PREDICTIONS')))
        app.admit_pack(load_pack(args.data_pack), predictions=predictions)
        app.attach_originals_from_pack(args.data_pack)
    if args.seed_demo:
        app.seed_demo()
    if not (args.live_intake or args.data_pack or args.seed_demo):
        from poc.wayfarer_workflow.pack import DEFAULT_PACK
        original_pack = args.original_data_pack or DEFAULT_PACK
        if args.original_data_pack or original_pack.exists():
            app.attach_originals_from_pack(original_pack)
    accounts_path = args.accounts_state or (Path('poc/output/application/poc.sqlite') if args.live_intake else state)
    if args.live_intake and not accounts_path.is_file():
        parser.error('Existing demo account database required; configure --accounts-state before live intake')
    accounts = LocalAccounts(accounts_path)
    capability = accounts.ensure_bootstrap()
    server = POCServer(('127.0.0.1', args.port), app, accounts, args.web_root, demo_login=args.demo_login)
    if worker:
        worker.start()
    url = f'http://127.0.0.1:{server.server_port}/'
    print('Wayfarer connected PoC: ' + url, flush=True)
    if capability:
        print('Protected account setup is ready. Use --open or read the private bootstrap-token file locally; never share it.', flush=True)
    if args.open:
        target = url + ('#setup_token=' + capability.read_text().strip() if capability else '')
        browser = os.environ.get('BROWSER')
        if browser:
            subprocess.run([browser, target], capture_output=True, timeout=20, check=False)
        else:
            import webbrowser
            webbrowser.open(target)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if worker:
            worker.stop()
        server.server_close()


if __name__ == '__main__':
    main()
