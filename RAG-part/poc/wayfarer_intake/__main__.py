"""Read-only source check and local upload-kit preparation for the fixed ten."""
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from .config import DEMO_IDS, load_env
from poc.wayfarer_workflow.pack import DEFAULT_PACK, _source


def prepare_kit(source_path, destination):
    destination = Path(destination)
    destination.mkdir(parents=True, mode=0o700, exist_ok=True)
    if destination.is_symlink():
        raise ValueError('UNSAFE_UPLOAD_DIRECTORY')
    result = []
    with ExitStack() as stack:
        source = _source(source_path, stack)
        for cid in DEMO_IDS:
            names = sorted(n for n in source.entries if n.startswith('claims/' + cid + '/') and n.lower().endswith('.pdf'))
            if not names:
                raise ValueError('DEMO_CLAIM_DOCUMENTS_NOT_FOUND')
            path = destination / (cid + '.zip')
            # Exclusive creation protects any existing upload material.
            with path.open('xb') as stream:
                os.chmod(path, 0o600)
                with ZipFile(stream, 'w', ZIP_DEFLATED) as archive:
                    for name in names:
                        archive.writestr(Path(name).name, source.read(name))
            result.append({'claim_id': cid, 'file': path.name, 'documents': len(names),
                           'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
    manifest = {'classification': 'fictional_benchmark', 'labels_included': False, 'claims': result}
    (destination / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true', help='Verify configured sources and inspect filtered submission metadata; no Azure sends')
    mode.add_argument('--prepare-upload-kit', action='store_true', help='Copy only the ten fictional claim PDF packets locally; no cloud upload')
    parser.add_argument('--env-file', type=Path, default=Path('.env'))
    parser.add_argument('--reference-pack', type=Path, default=DEFAULT_PACK)
    parser.add_argument('--output', type=Path, default=Path('poc/output/demo-upload'))
    args = parser.parse_args()
    try:
        if args.check:
            from .google import GoogleSources
            with GoogleSources(load_env(args.env_file)) as sources:
                status = sources.status()
                items = sources.discover()
                print(json.dumps({'sources': status, 'discovered': len(items), 'errors': sources.errors}))
        else:
            result = prepare_kit(args.reference_pack, args.output)
            print(json.dumps({'prepared_claims': len(result['claims']), 'output': str(args.output), 'labels_included': False}))
    except Exception as error:
        from .worker import _code
        print(json.dumps({'error': 'OUTPUT_ALREADY_EXISTS' if isinstance(error, FileExistsError) else _code(error)}))
        raise SystemExit(1) from None


if __name__ == '__main__':
    main()
