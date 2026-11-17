"""Local synthetic CLI; stdout is JSON only and failures never echo input."""
import argparse
import json
import sys
from pathlib import Path
from .pipeline import process_bundle, parse_json, _error
from .contracts import Usage
from .errors import BoundaryError
from .providers import DisabledProvider


def main():
    parser = argparse.ArgumentParser(description='Wayfarer Person 1 synthetic-only AI boundary')
    parser.add_argument('--input', required=True, help='Explicit local synthetic JSON envelope; no raw documents/ZIP')
    parser.add_argument('--mode', choices=['fixture', 'actual'], default='fixture')
    args = parser.parse_args()
    try:
        path = Path(args.input)
        if path.suffix != '.json' or path.is_symlink() or path.stat().st_size > 1_000_000:
            raise BoundaryError('INVALID_SCHEMA')
        bundle = parse_json(path.read_text(encoding='utf-8'))
        result = process_bundle(bundle, provider=DisabledProvider() if args.mode == 'actual' else None)
    except (OSError, UnicodeError, ValueError, BoundaryError):
        result = _error('INVALID_SCHEMA', None, Usage().model_dump(mode='json'))
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 2 if 'error' in result else 0


if __name__ == '__main__':
    sys.exit(main())
