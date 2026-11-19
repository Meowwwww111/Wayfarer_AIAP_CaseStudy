"""Generic development/final-run controls using exposed SYNTHETIC cases only."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
from eval.run import load_cases
from eval.datasets import DatasetManifest, CaseDescriptor, DatasetAuthorization, DatasetError, case_digest, source_digest, dataset_fingerprint, load_dataset
from eval.custodian import CustodianFrozenConfig, FrozenVersion, AtomicRunLedger, run_dataset
from poc.wayfarer_ai.pipeline import process_bundle


class SyntheticResolver:
    def __init__(self, cases):
        self.cases = cases
        self.calls = 0
    def resolve(self, descriptor):
        self.calls += 1
        return deepcopy(self.cases[descriptor.caseRef])


class SyntheticCustodian:
    def authorize(self, manifest, split):
        if manifest.dataClassification != 'synthetic':
            raise DatasetError('DATASET_PERMISSION_DENIED')
        return DatasetAuthorization(datasetFingerprint=dataset_fingerprint(manifest),split=split,
            permissionRef='synthetic-custody',custody='trusted_custodian' if split=='test' else 'not_required',exposureState='synthetic_demo')


def make_example():
    originals=load_cases()
    cases=[]
    for original, identity, family, split in [(originals[0],'arbitrary-development-id','synthetic-family-A','development'),
                                             (originals[-1],'arbitrary-final-id','synthetic-family-B','test')]:
        case={key:deepcopy(original[key]) for key in ['caseId','family','revision','split','bundle','expected']}
        case.update(caseId=identity,family=family,split=split)
        cases.append(case)
    descriptors=[CaseDescriptor(caseId=c['caseId'],familyId=c['family'],split=c['split'],revision=c['revision'],
                  caseRef='ref-'+c['caseId'],caseDigest=case_digest(c),sourceDigest=source_digest(c),labelAuthority='developer_synthetic',
                  labelRef='labels-'+c['caseId'],labelVersion='synthetic-labels-v1',labelStatus='labelled') for c in cases]
    manifest=DatasetManifest(datasetId='synthetic-generic-demo',version='synthetic-v1',dataClassification='synthetic',caseCount=len(cases),cases=descriptors)
    resolver=SyntheticResolver({d.caseRef:c for d,c in zip(descriptors,cases)})
    return manifest,resolver,SyntheticCustodian()


def freeze_current_demo():
    roles={'extraction':['poc/wayfarer_ai/providers.py'],'prompt':['poc/prompts/extraction-v1.txt'],
           'configuration':['poc/wayfarer_ai/contracts.py'],'provider':['poc/wayfarer_ai/providers.py'],
           'policy':['eval/fixtures/normal.json'],'harness':['eval/smoke_dataset.py'],
           'evaluator':['eval/run.py','eval/datasets.py','eval/custodian.py']}
    return CustodianFrozenConfig(**{role:FrozenVersion(version='synthetic-'+role+'-v1',
        digest=hashlib.sha256(b''.join(Path(path).read_bytes() for path in paths)).hexdigest()) for role,paths in roles.items()})


def run_smoke():
    manifest,resolver,authority=make_example()
    frozen=freeze_current_demo()
    development=run_dataset(manifest,split='development',resolver=resolver,processor=process_bundle,authority=authority,
                            frozen=frozen,observed_fingerprint=freeze_current_demo().fingerprint())
    with tempfile.TemporaryDirectory() as directory:
        ledger=AtomicRunLedger(Path(directory)/'synthetic-run.json')
        final=run_dataset(manifest,split='test',resolver=resolver,processor=process_bundle,authority=authority,
                          frozen=frozen,observed_fingerprint=freeze_current_demo().fingerprint(),ledger=ledger)
        before=resolver.calls
        denied=False
        try:run_dataset(manifest,split='test',resolver=resolver,processor=process_bundle,authority=authority,
                        frozen=frozen,observed_fingerprint=freeze_current_demo().fingerprint(),ledger=AtomicRunLedger(ledger.path))
        except DatasetError as error:denied=error.code=='RUN_ALREADY_CLAIMED'
        no_extra_reads=before==resolver.calls
        record=json.loads(ledger.path.read_text())
    before=resolver.calls
    declared_real=manifest.model_dump()
    declared_real['dataClassification']='sanitized_client'
    for descriptor in declared_real['cases']:descriptor['labelAuthority']='finance_confirmed'
    real_denied=False
    try:load_dataset(declared_real,split='development',resolver=resolver)
    except DatasetError as error:real_denied=error.code=='DATASET_PERMISSION_DENIED'
    checks={'arbitraryCaseIds':development['cases'][0]['caseId']=='arbitrary-development-id',
            'actualSplitMetadata':development['dataset']['split']=='development' and final['dataset']['split']=='test',
            'testCountNotHardcodedZero':final['dataset']['heldOutCaseCount']==1,
            'syntheticExposureExplicit':final['dataset']['exposureState']=='synthetic_demo',
            'frozenVersionsRecorded':'freeze' in final,
            'oneAttemptLedger':denied and no_extra_reads and record['status']=='complete',
            'realClaimsNeedTrustedPermission':real_denied and resolver.calls==before,
            'developmentFactsCorrect':development['metrics']['extraction']['correctFacts']==development['metrics']['extraction']['expectedFacts'],
            'finalDemoFactsCorrect':final['metrics']['extraction']['correctFacts']==final['metrics']['extraction']['expectedFacts']}
    return {'measurementKind':'Exposed synthetic development/test CONTROL DEMONSTRATION; no independent heldout data',
            'actualProviderCalls':0,'actualClientEvaluation':'not run','actualPerson2Custodian':'not connected',
            'checks':checks,'passed':all(checks.values()),'developmentReport':development,'syntheticTestReport':final,
            'limits':'Trusted authority/freeze observations are host assertions; ledger prevents repeats at its configured record, not global identity or untouched-data proof.'}


if __name__=='__main__':
    result=run_smoke()
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['passed'] else 1)
