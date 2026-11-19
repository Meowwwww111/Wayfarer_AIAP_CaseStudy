"""One explicit live pass over the frozen training sources, without label access.

The application owns durable attempt receipts, scoring and release decisions.
This adapter only applies effective instructions, records normalized provider
observations and invokes the existing complete-batch reconciliation rules.
"""
from copy import deepcopy
import re

from poc.wayfarer_workflow.azure import AzureWorkflowExtractor, effective_prompt_digest
from poc.wayfarer_workflow.runner import build_batch


def _source_only(value, path=()):
    if isinstance(value, dict):
        for key, item in value.items():
            if type(key) is not str:
                raise ValueError('INVALID_MAINTENANCE_SOURCE')
            if path == ('metadata',) and key == 'labels_loaded' and item is False:
                continue
            normalized = re.sub(r'[^a-z0-9]', '', key.casefold())
            if any(marker in normalized for marker in ('label', 'expected', 'answer', 'gold', 'groundtruth')):
                raise ValueError('MAINTENANCE_LABELS_FORBIDDEN')
            _source_only(item, (*path, key))
    elif isinstance(value, (list, tuple)):
        for item in value:
            _source_only(item, path)


def _validate_pack(pack):
    # Importing the fixed identifier list never reads the bundle or references.
    from .maintenance_data import TRAIN_IDS

    if (type(pack) is not dict or set(pack) != {'metadata', 'policy', 'claims'}
            or type(pack['metadata']) is not dict or type(pack['policy']) is not dict
            or pack['metadata'].get('classification') != 'fictional_benchmark'
            or type(pack['claims']) is not list
            or any(type(claim) is not dict for claim in pack['claims'])
            or [claim.get('claim_id') for claim in pack['claims']] != list(TRAIN_IDS)):
        raise ValueError('MAINTENANCE_TRAINING_ONLY')
    _source_only(pack)


class _ObservedExtractor:
    """Keep durable receipt failures from the batch runner's fallback handler."""

    def __init__(self, extractor, on_attempt):
        self.extractor = extractor
        self.on_attempt = on_attempt
        self.error = None

    @property
    def version(self):
        return self.extractor.version

    @property
    def usage(self):
        return self.extractor.usage

    @property
    def configuration_fingerprint(self):
        return self.extractor.configuration_fingerprint

    def extract(self, claim):
        try:
            self.on_attempt(claim['claim_id'], 'Sending')
            observation = self.extractor.extract(claim)
            self.on_attempt(claim['claim_id'], 'Recorded',
                            observation=deepcopy(observation), usage=self.usage)
            return observation
        except Exception as error:
            self.error = error
            raise

    def check_error(self, *_):
        # build_batch intentionally turns extraction exceptions into abstentions.
        # Its progress callback runs outside that handler, allowing a failed
        # durable receipt to stop the run before another provider request.
        if self.error is not None:
            raise self.error


def make_live_runner(config, transport=None):
    """Create a host-enabled runner; construction starts no provider activity.

    ``run(source_pack, candidate, on_attempt)`` executes exactly one complete
    training batch. ``on_attempt`` is called before each extractor invocation
    with phase ``Sending`` and after it returns with phase ``Recorded``, the
    normalized observation and cumulative usage. Exceptions propagate without
    retries so the application can retain unresolved durable attempt states.
    """
    def run(source_pack, candidate, on_attempt):
        pack = deepcopy(source_pack)
        _validate_pack(pack)
        if (type(candidate) is not dict
                or type(candidate.get('candidate_id')) is not str
                or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', candidate['candidate_id'])
                or type(candidate.get('configuration_digest')) is not str
                or not re.fullmatch(r'[a-f0-9]{64}', candidate['configuration_digest'])
                or not callable(on_attempt)):
            raise ValueError('INVALID_MAINTENANCE_CANDIDATE')
        candidate = deepcopy(candidate)
        addendum = candidate.get('prompt_addendum', '')
        prompt_digest = effective_prompt_digest(addendum)
        extractor = _ObservedExtractor(AzureWorkflowExtractor(
            config, allow_external=True, allow_unpriced=True,
            transport=transport, prompt_addendum=addendum), on_attempt)
        batch = build_batch(pack, extractor=extractor, progress=extractor.check_error)
        batch.update(candidate_id=candidate['candidate_id'],
                     configuration_digest=candidate['configuration_digest'],
                     effective_prompt_sha256=prompt_digest)
        return batch

    return run
