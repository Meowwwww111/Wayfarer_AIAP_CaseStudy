"""Score only after final predictions have been saved. No model calls."""
import argparse
from copy import deepcopy
import csv
import hashlib
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile
sys.path.insert(0,str(Path.cwd()/'Wayfarer_llm_comparison'))
from evaluate_development import evaluate
from run_comparison import DEVELOPMENT_IDS
from run_final import IDS

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run-dir',type=Path,default=Path('outputs/final_evaluation'))
    p.add_argument('--labels',type=Path,default=Path('Wayfarer_scoring_only.zip'))
    a=p.parse_args()
    if not (a.run_dir/'completed.json').is_file():p.error('A completed frozen batch is required before scoring.')
    with ZipFile(a.labels) as archive:
        matches=[n for n in archive.namelist() if n.endswith('final_test/checked_claims.csv')]
        if len(matches)!=1:p.error('Expected one final-test scoring CSV in the scoring archive.')
        labels=list(csv.DictReader(io.StringIO(archive.read(matches[0]).decode('utf-8-sig'))))
    if {r['claim_id'] for r in labels}!=IDS or len(labels)!=10:p.error('Scoring labels do not match the reserved set.')
    outputs=[]
    dataset=None
    hashes={}
    for name in ['baseline.json','model_results.json']:
        raw=(a.run_dir/name).read_bytes();hashes[name]=hashlib.sha256(raw).hexdigest()
        report=json.loads(raw)
        if report.get('dataset') not in {'final_test','post_evaluation'}:p.error('Frozen evaluation predictions required.')
        if dataset is not None and dataset != report['dataset']:p.error('Mixed evaluation datasets.')
        dataset=report['dataset']
        report=deepcopy(report)
        # Reuse the checked scoring arithmetic; this local adapter does not
        # change the saved final-test dataset classification or input files.
        report['dataset']='development'
        if name=='baseline.json':
            report.update(batch_id=report['run_id'],selected_claims=sorted(IDS),approaches=['python'],repeats=1)
            for row in report['results']:row.update(approach='python',repeat=1)
        if set(report['selected_claims'])!=IDS:p.error('Unexpected prediction IDs.')
        result=evaluate(report,labels);result['dataset']=dataset;outputs.append(result)
    with (a.run_dir/'scores.json').open('x') as f:
        json.dump({'dataset':dataset,'prediction_hashes':hashes,'evaluations':outputs,
                   'complete_review_passes':None,'note':'Exact amounts only; human assessment remains separate.'},f,indent=2)
    for result in outputs:
        for row in result['summaries']:
            print(f"{row['approach']} repeat {row['repeat']}: {row['amount_matches']}/{row['claims']} amounts; {row['processing_failures']} failures; median {row['median_seconds']:.2f}s")
if __name__=='__main__':main()
