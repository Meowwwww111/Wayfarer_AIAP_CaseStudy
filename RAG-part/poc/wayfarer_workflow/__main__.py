"""Run the local fictional benchmark, then serve its Finance review workspace."""
import argparse
import errno
import json
from pathlib import Path
import sys

from .store import WorkflowError, WorkflowStore


DEFAULT_PACK = Path('AI-Processing-part/wayfarer-person-1-ai-bundle-2026-11-17-v4.zip')
DEFAULT_OUTPUT = Path('poc/output/wayfarer')
DEFAULT_HARNESS_PACK = Path('Harness-part/wayfarer-person-2-harness-bundle-2026-11-17-v4.zip')
DEFAULT_HARNESS_STATE = Path('poc/output/harness/harness.sqlite')


def _pairs(values):
    result = {}
    for key, value in values:
        if key in result:
            raise WorkflowError('INVALID_PREDICTIONS')
        result[key] = value
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    run = sub.add_parser('run', help='Create frozen label-free batch predictions and local state')
    run.add_argument('--data-pack', type=Path, default=DEFAULT_PACK)
    run.add_argument('--output-dir', type=Path, default=DEFAULT_OUTPUT)
    run.add_argument('--extractor', choices=['deterministic', 'azure'], default='deterministic')
    run.add_argument('--allow-external', action='store_true')
    run.add_argument('--allow-unpriced', action='store_true')
    serve = sub.add_parser('serve', help='Open a loopback-only fictional Finance workspace')
    serve.add_argument('--state', type=Path, default=DEFAULT_OUTPUT / 'workflow.sqlite')
    serve.add_argument('--port', type=int, default=8765)
    serve.add_argument('--export-dir', type=Path)
    initialize = sub.add_parser('harness-init', help='Validate and admit the fictional pack into the authoritative Finance harness')
    initialize.add_argument('--data-pack', type=Path, default=DEFAULT_HARNESS_PACK)
    initialize.add_argument('--predictions', type=Path, help='Optional frozen AI predictions; never makes new provider calls')
    initialize.add_argument('--state', type=Path, default=DEFAULT_HARNESS_STATE)
    harness_serve = sub.add_parser('harness-serve', help='Serve the role-aware Finance harness with selected approval snapshots')
    harness_serve.add_argument('--state', type=Path, default=DEFAULT_HARNESS_STATE)
    harness_serve.add_argument('--port', type=int, default=8765)
    harness_serve.add_argument('--export-dir', type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == 'harness-init':
            from .authority import PackAuthority
            from .harness import FinanceHarness
            from .identity import DemoSessions
            from .pack import load_pack
            from .runner import build_batch
            from .store import fingerprint
            pack = load_pack(args.data_pack)
            if args.predictions is not None:
                with args.predictions.open('rb') as stream:
                    raw = stream.read(16 * 1024 * 1024 + 1)
                if len(raw) > 16 * 1024 * 1024:
                    raise WorkflowError('PREDICTIONS_TOO_LARGE')
                batch = json.loads(raw, object_pairs_hook=_pairs,
                                   parse_constant=lambda _: (_ for _ in ()).throw(WorkflowError('INVALID_PREDICTIONS')))
            else:
                batch = build_batch(pack)
            sessions = DemoSessions()
            principal = sessions.resolve(sessions.create('finance'))
            service = FinanceHarness(args.state, PackAuthority(pack))
            result = service.import_batch(batch, principal, 'intake-' + fingerprint(batch)[:32])
            print(json.dumps({**result, 'state': str(args.state), 'classification': 'fictional_benchmark',
                              'provider_calls_this_initialization': 0, 'approval': 'not created; user review required'}))
            return 0
        if args.command == 'harness-serve':
            if not args.state.is_file() or not 0 <= args.port <= 65535:
                raise WorkflowError('STATE_OR_PORT_INVALID')
            from .harness_dashboard import serve as serve_harness
            serve_harness(args.state, port=args.port, export_dir=args.export_dir)
            return 0
        if args.command == 'serve':
            if not args.state.is_file() or not 0 <= args.port <= 65535:
                raise WorkflowError('STATE_OR_PORT_INVALID')
            from .dashboard import serve as serve_dashboard
            serve_dashboard(args.state, port=args.port, export_dir=args.export_dir)
            return 0
        if (args.output_dir / 'predictions.json').exists():
            raise WorkflowError('OUTPUT_EXISTS_CHOOSE_A_NEW_RUN_DIRECTORY')
        extractor = None
        if args.extractor == 'azure':
            if not args.allow_external or not args.allow_unpriced:
                raise WorkflowError('AZURE_REQUIRES_EXPLICIT_EXTERNAL_AND_UNPRICED_FLAGS')
            from .azure import AzureWorkflowExtractor
            from poc.wayfarer_ai.azure_provider import AzureConfig
            extractor = AzureWorkflowExtractor(AzureConfig.from_env(), allow_external=True, allow_unpriced=True)
        from .pack import load_pack
        from .runner import build_batch
        def progress(index, total, claim_id):
            if extractor is not None:
                print(json.dumps({'processed': index, 'total': total, 'claim_id': claim_id,
                                  'external_calls': extractor.usage['external_calls']}), file=sys.stderr, flush=True)
        batch = build_batch(load_pack(args.data_pack), extractor=extractor, progress=progress)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        predictions = args.output_dir / 'predictions.json'
        with predictions.open('x', encoding='utf-8') as handle:
            json.dump(batch, handle, indent=2, ensure_ascii=False, allow_nan=False)
            handle.write('\n')
        state = args.output_dir / 'workflow.sqlite'
        current = WorkflowStore(state).ingest(batch)
        print(json.dumps({'run_id': current['run_id'], 'claims': len(batch['claims']),
                          'review_ready': sum(c['status'] == 'ReviewReady' for c in batch['claims']),
                          'superseded': sum(c['status'] == 'Superseded' for c in batch['claims']),
                          'blocked': sum(c['status'] == 'NeedsInformation' for c in batch['claims']),
                          'usage': batch['usage'], 'predictions': str(predictions), 'state': str(state),
                          'classification': batch['classification'], 'expected_labels_used': False}))
        return 0
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
        if (isinstance(error, OSError) and error.errno == errno.EADDRINUSE
                and args.command in ('serve', 'harness-serve')):
            print(json.dumps({'error': 'PORT_IN_USE', 'url': f'http://127.0.0.1:{args.port}',
                              'help': f'Port {args.port} is already in use. If the dashboard is already running, open the URL. Otherwise stop the process using this port or choose another with --port.'}), file=sys.stderr)
            return 2
        print(json.dumps({'error': 'WORKFLOW_INPUT_OR_OPERATION_FAILED',
                          'help': 'Check the supplied pack, output directory and explicit model flags.'}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
