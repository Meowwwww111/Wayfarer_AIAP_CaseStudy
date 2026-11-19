"""Offline synthetic PDF -> trusted mock admission -> Azure mock ->1.3 candidate."""
from decimal import Decimal
import hashlib
import json
import httpx
from eval.fixtures.permitted_example import make_example
from poc.wayfarer_ai.admission import PermittedEvidenceBroker
from poc.wayfarer_ai.azure_pipeline import process_azure_request, validate_azure_candidate
from poc.wayfarer_ai.azure_provider import AzureConfig, AzureProvider
from poc.wayfarer_ai.documents import AdmittedDocumentDecoder
from poc.wayfarer_ai.errors import BoundaryError


def run_smoke():
    request, source, authority=make_example()
    config=AzureConfig('https://synthetic.example.test/v1','SYNTHETIC-KEY','synthetic-chat',Decimal('2'),'synthetic-pricing')
    fingerprint=hashlib.sha256((config.endpoint+'|'+config.chatDeployment).encode()).hexdigest()
    decoder=AdmittedDocumentDecoder()
    denied=False
    try:PermittedEvidenceBroker(request,source=source,decoder=decoder,provider_fingerprint=fingerprint)
    except BoundaryError as error:denied=error.code=='PRIVACY_BLOCKED'
    before=source.calls
    broker=PermittedEvidenceBroker(request,authority=authority,source=source,decoder=decoder,provider_fingerprint=fingerprint)
    observations=[]
    def handler(wire):
        body=json.loads(wire.content)
        data=json.loads(body['messages'][1]['content'])
        passages=data['untrustedPassages']
        target=next(p for p in passages if p['readable'] and 'SYNTHETIC-TOUR' in p['text'])
        observations.append(True)
        content={'facts':[{'field':'tourRef','value':'SYNTHETIC-TOUR','citations':[target['citation']]}]}
        return httpx.Response(200,json={'choices':[{'finish_reason':'stop','message':{'role':'assistant','content':json.dumps(content)}}],
                                      'usage':{'prompt_tokens':200,'completion_tokens':50,'total_tokens':250}})
    provider=AzureProvider(config,allow_external=True,citation_handles=True,transport=httpx.MockTransport(handler))
    response=process_azure_request(request,broker,provider)
    candidate=validate_azure_candidate(response,request,broker)
    authority.revoked=True
    refused=False
    try:broker.resolve(request,candidate.facts[0].citations[0])
    except BoundaryError as error:refused=error.code=='PRIVACY_BLOCKED'
    checks={'defaultDenialBeforeFetch':denied and before==0,'pdfAndJsonDecoded':source.calls==2,
            'version13':candidate.schemaVersion=='1.3','exactPhysicalPdfPage':candidate.facts[0].citations[0].page==1,
            'physicalAnchor':candidate.facts[0].citations[0].anchor=='page-1-text',
            'blankPageIsExplicitGap':any(i.reason=='UNREADABLE' for i in candidate.missingInformation),
            'candidateUnverified':candidate.facts[0].status=='unverified','revocationBlocksCachedRead':refused}
    return {'measurementKind':'Synthetic authority/source simulation and offline HTTP MockTransport only',
            'actualProviderCalls':0,'actualClientDataProcessed':False,'actualPerson2Integration':'pending',
            'mockTransportRequests':len(observations),'checks':checks,'passed':all(checks.values()),
            'candidateOutcome':candidate.outcome,'note':'Synthetic approvals and sanitized-origin projection are not real client permission or a sanitization guarantee.'}


if __name__=='__main__':
    report=run_smoke()
    print(json.dumps(report,indent=2))
    raise SystemExit(0 if report['passed'] else 1)
