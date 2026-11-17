"""Local synthetic CLI. Azure configuration and transport require explicit mode."""
import argparse
from copy import deepcopy
import json
import sys
from pathlib import Path
from .pipeline import process_bundle, parse_json, _error
from .contracts import AzureUsage, AzureUnpricedUsage, Usage
from .errors import BoundaryError


def azure_request_bundle(bundle, *, budget_usd=None, max_output_tokens=None, allow_unpriced=False):
    """Explicit CLI projection to 1.1; the in-process seam never upgrades silently."""
    result = deepcopy(bundle)
    if not isinstance(result, dict) or not isinstance(result.get('request'), dict):
        raise BoundaryError('INVALID_SCHEMA')
    request = result['request']
    if not isinstance(request.get('schemaVersion', '1.0'), str) or not isinstance(request.get('limits', {}), dict):
        raise BoundaryError('INVALID_SCHEMA')
    if allow_unpriced:
        if budget_usd is not None or request.get('schemaVersion', '1.0') not in {'1.0', '1.1', '1.2'}:
            raise BoundaryError('INVALID_SCHEMA')
        request.update(schemaVersion='1.2', configurationVersion='azure-synthetic-unpriced-v1',
                       promptVersion='azure-extraction-prompt-v1', spendPolicy='user_approved_unpriced')
        request.setdefault('limits', {})['maxCostUsd'] = None
        request['limits']['maxAttempts'] = 1
    if request.get('schemaVersion', '1.0') == '1.0':
        request.update(schemaVersion='1.1', promptVersion='azure-extraction-prompt-v1',
                       configurationVersion='azure-synthetic-v1')
    limits = request.setdefault('limits', {})
    if budget_usd is not None:
        limits['maxCostUsd'] = budget_usd
    if max_output_tokens is not None:
        limits['maxOutputTokens'] = max_output_tokens
    return result


def main():
    parser = argparse.ArgumentParser(description='Wayfarer Person 1 synthetic-only AI boundary')
    parser.add_argument('--input', help='Explicit local synthetic JSON envelope; no raw documents/ZIP')
    parser.add_argument('--mode', choices=['fixture', 'actual', 'azure'], default='fixture')
    parser.add_argument('--check-config', action='store_true', help='Read selected configuration; print boolean readiness only, no HTTP')
    parser.add_argument('--env-file', type=Path, default=Path('.env'))
    parser.add_argument('--allow-external', action='store_true', help='Explicit opt-in for an authorized synthetic provider request')
    parser.add_argument('--allow-unpriced', action='store_true', help='Explicitly accept unknown dollar cost; token/time limits remain enforced')
    parser.add_argument('--citation-handles', action='store_true', help='Reduce provider tokens using exact broker-issued citation handles')
    parser.add_argument('--budget-usd', help='Positive per-operation reservation budget for Azure; zero blocks sending')
    parser.add_argument('--max-output-tokens', type=int, help='Azure completion cap, including reasoning tokens')
    args = parser.parse_args()
    if not args.input and not args.check_config:
        parser.error('--input is required unless --check-config is used')
    azure_mode = args.mode in {'azure', 'actual'}
    try:
        if args.check_config:
            if azure_mode:
                from .azure_provider import AzureConfig
                result = dict(mode='azure', **AzureConfig.from_env(args.env_file).as_dict(), externalCalls=0)
            else:
                result = {'mode': 'fixture', 'configured': True, 'externalCalls': 0}
            print(json.dumps(result, indent=2))
            return 0
        path = Path(args.input)
        if path.suffix != '.json' or path.is_symlink() or path.stat().st_size > 1_000_000:
            raise BoundaryError('INVALID_SCHEMA')
        bundle = parse_json(path.read_text(encoding='utf-8'))
        if azure_mode:
            from .azure_pipeline import process_azure_bundle
            provider = None
            if args.allow_external:
                from .azure_provider import AzureConfig, AzureProvider
                provider = AzureProvider(AzureConfig.from_env(args.env_file), allow_external=True,
                                         allow_unpriced=args.allow_unpriced, citation_handles=args.citation_handles)
            result = process_azure_bundle(azure_request_bundle(
                bundle, budget_usd=args.budget_usd, max_output_tokens=args.max_output_tokens,
                allow_unpriced=args.allow_unpriced), provider)
        else:
            result = process_bundle(bundle)
    except (OSError, UnicodeError, ValueError, BoundaryError) as exc:
        code = exc.code if isinstance(exc, BoundaryError) else 'INVALID_SCHEMA'
        if azure_mode:
            from .azure_pipeline import _failure
            import time
            usage_model = AzureUnpricedUsage if args.allow_unpriced else AzureUsage
            result = _failure(code, None, usage_model().model_dump(mode='json'), time.monotonic())
        else:
            result = _error(code, None, Usage().model_dump(mode='json'))
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 2 if 'error' in result else 0


if __name__ == '__main__':
    sys.exit(main())
