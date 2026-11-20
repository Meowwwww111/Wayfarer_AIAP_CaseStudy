"""Freeze and run reserved inputs; never reads scoring labels."""
import argparse
import asyncio
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from datetime import datetime, timezone

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / 'Wayfarer_llm_comparison'))
import run_comparison as comparison
from wayfarer_llm.config import load_settings
from wayfarer_llm.model import safe_payload

IDS = {'C-0902','C-0903','C-0904','C-0910','C-0913','C-0914','C-0915','C-0923','C-0925','C-0926'}

def dump(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')

def fingerprint_code():
    paths=[]
    for folder in ['Wayfarer_llm_comparison','Wayfarer_baseline','Wayfarer_final_evaluation']:
        paths.extend(p for p in (ROOT/folder).rglob('*.py') if '__pycache__' not in p.parts)
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,default=Path('final_test/data-pack'))
    parser.add_argument('--output-dir',type=Path,default=Path('outputs/final_evaluation'))
    parser.add_argument('--repeats',type=int,default=4)
    parser.add_argument('--post-evaluation', action='store_true', help='Label a diagnostic rerun after fixes on exposed cases.')
    args=parser.parse_args()
    dataset = 'post_evaluation' if args.post_evaluation else 'final_test'
    if args.post_evaluation and args.output_dir == Path('outputs/final_evaluation'):
        args.output_dir = Path('outputs/post_evaluation_reader_v2')
    if not 1 <= args.repeats <= 4: parser.error('Use 1–4 repeats, chosen before running.')
    # Check names only before freezing; do not inspect expected outcomes.
    folders={p.name for p in (args.data/'claims').iterdir() if p.is_dir()}
    if folders != IDS: parser.error('Input folder must contain exactly the ten reserved claims.')
    if any(p.name=='checked_claims.csv' for p in args.data.rglob('*')):
        parser.error('Remove scoring labels from the inference input folder.')
    if subprocess.check_output(['git','status','--porcelain','--untracked-files=normal'],text=True).strip():
        parser.error('Commit intended code changes and resolve untracked files before freezing.')
    settings=load_settings()
    args.output_dir.mkdir(parents=True,exist_ok=False)
    before=fingerprint_code()
    dump(args.output_dir/'freeze.json',{'created_at_utc':datetime.now(timezone.utc).isoformat(),
         'dataset':dataset,'git_commit':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
         'code_versions':before,'selected_claims':sorted(IDS),'repeats':args.repeats,
         'settings':settings.public(),'endpoint_fingerprint':hashlib.sha256(settings.endpoint.encode()).hexdigest(),
         'limitations':(['Reader improved after inspecting frozen-evaluation failures; this is not an unseen test.'] if args.post_evaluation else []) + ['Earlier planning review saw the answer key; do not claim wholly unseen evaluation.',
                        'One frozen evaluation batch; repeats assess variation, not additional independent cases.',
                        'Human payment approval is required.']})
    # Reuse the existing baseline with the same core imports as the model approaches.
    spec=importlib.util.spec_from_file_location('final_baseline',ROOT/'Wayfarer_baseline/run_baseline.py')
    baseline=importlib.util.module_from_spec(spec);spec.loader.exec_module(baseline)
    report=baseline.run_batch(args.data)
    report['dataset']=dataset;safe_payload(report)
    dump(args.output_dir/'baseline.json',report)
    # Explicitly scope the reused runner to reserved IDs in this process only.
    # The installed development runner and its guard remain unchanged on disk.
    comparison.DEVELOPMENT_IDS=IDS
    path=asyncio.run(comparison.run(args.data,sorted(IDS),['workflow','agent'],args.repeats,settings,args.output_dir))
    report=json.loads(path.read_text());report['dataset']=dataset
    report['evaluation_freeze']='freeze.json'
    report['notes'].append('Reserved-input batch; prior planning exposure disclosed in freeze.json.')
    dump(args.output_dir/'model_results.json',report)
    if fingerprint_code()!=before: raise RuntimeError('Code changed during evaluation; retain outputs but invalidate freeze.')
    dump(args.output_dir/'completed.json',{'baseline':'baseline.json','models':'model_results.json','code_unchanged':True})
    print('Finished. Predictions saved before scoring. Do not tune on these outcomes and rerun as an unseen test.')

if __name__=='__main__':
    try: main()
    except Exception:
        print('Final run stopped. Retain its output directory and inspect the setup or partial records; no automatic restart.',file=sys.stderr)
        raise
