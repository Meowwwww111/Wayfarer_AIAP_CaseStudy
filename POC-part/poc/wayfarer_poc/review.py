"""Finance review projection and exact-revision commands."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from poc.wayfarer_workflow.harness import REASONS, _now
from poc.wayfarer_workflow.operations import reserve_operation, finish_operation, get_operation
from poc.wayfarer_workflow.runner import MODEL_FIELDS
from poc.wayfarer_workflow.rules import calculate_batch
from poc.wayfarer_workflow.store import WorkflowError, canonical, fingerprint
from poc.wayfarer_workflow.exports import validate_workbook, SYNTHETIC_TEMPLATE
from .common import require_role, text


def assessment(claim):
    calc = claim.get('calculation')
    if claim.get('reconciliation_required') or not calc or calc['status'] not in ('ReviewReady', 'Superseded') or calc.get('calculated_amount') is None:
        return 'hold'
    return 'difference' if calc.get('reasons') else 'ready'


class ReviewMixin:
    def _store_documents(self, db, run, cid, revision, source):
        grouped = {}
        for section in source.get('sections', []):
            grouped.setdefault(section['document'], []).append(section)
        for citation in source.get('citations', []):
            if citation.get('page') is None:
                grouped.setdefault(citation['document'], []).append({'document': citation['document'], 'page': 1,
                    'kind': 'reference', 'text': citation['quote']})
        present_kinds = {s.get('kind') for s in source.get('sections', [])}
        for kind in ('claim', 'manifest', 'rooming', 'boarding'):
            if kind not in present_kinds:
                grouped.setdefault(f'claims/{cid}/{kind}.pdf', [])
        for name, sections in grouped.items():
            pages = {}
            for index, section in enumerate(sections):
                fields = [c['field'] for c in source.get('citations', []) if c['document'] == name
                          and c['quote'] in section['text'] and (c['page'] or 1) == (section['page'] or 1)]
                pages.setdefault(section['page'] or 1, []).append({'locator': f'p{section["page"] or 1}:b{index + 1}',
                    'text': section['text'], 'fields': sorted(set(fields))})
            payload = {'projection': 'Authorized fictional source passages; original PDF layout is not reproduced.',
                       'pages': [{'page': p, 'blocks': blocks} for p, blocks in sorted(pages.items())]}
            digest = fingerprint(payload)
            did = 'doc-' + fingerprint([run, cid, revision, name])[:24]
            kind = sections[0].get('kind', 'reference') if sections else Path(name).stem
            state = 'Available' if sections else 'Missing'
            if 'UNREADABLE_' + kind.upper() in source.get('issues', []):
                state = 'Unreadable'
            prior = db.execute('SELECT digest FROM app_documents WHERE run_id=? AND claim_id=? AND name=? AND revision<? ORDER BY revision DESC LIMIT 1', (run, cid, name, revision)).fetchone()
            if state == 'Available' and prior and prior['digest'] != digest:
                state = 'Replaced'
            db.execute('INSERT OR IGNORE INTO app_documents VALUES(?,?,?,?,?,?,?,?,?)',
                       (did, run, cid, revision, name, kind, digest, state, canonical(payload)))

    def _documents(self, db, run, cid, revision):
        result = []
        for row in db.execute('SELECT * FROM app_documents WHERE run_id=? AND claim_id=? AND revision=? ORDER BY CASE kind WHEN \'claim\' THEN 0 WHEN \'manifest\' THEN 1 WHEN \'rooming\' THEN 2 ELSE 3 END,name', (run, cid, revision)):
            result.append({k: row[k] for k in ('document_id', 'name', 'kind', 'digest', 'state')})
            result[-1]['pages'] = len(json.loads(row['payload'])['pages'])
            original = self._original_metadata(db, row)
            if original:
                result[-1]['original'] = original
        return result

    def _enrich(self, db, run, claim, *, full=False, family=None):
        cid = claim['claim_id']
        meta = db.execute('SELECT payload FROM app_claim_metadata WHERE run_id=? AND claim_id=?', (run, cid)).fetchone()
        claim.update(json.loads(meta['payload']) if meta else {})
        claim.update(run_id=run, assessment=assessment(claim))
        claim['active_flags'] = db.execute("SELECT COUNT(*) FROM app_flags WHERE run_id=? AND claim_id=? AND state NOT IN ('Verified','Dismissed')", (run, cid)).fetchone()[0]
        batch = db.execute('SELECT b.batch_id FROM h_batches b JOIN h_members m ON b.batch_id=m.batch_id WHERE m.run_id=? AND m.claim_id=? AND m.revision=? ORDER BY b.created_at DESC LIMIT 1', (run, cid, claim['revision'])).fetchone()
        claim['active_batch'] = self.harness._batch(db, batch['batch_id']) if batch else None
        state = claim['active_batch']['state'] if batch else claim['state']
        claim['handoff'] = 'Exported' if state == 'Exported' else 'Export pending' if state == 'Approved' else state
        claim['duplicates'] = []
        for other in (family if family is not None else [self._claim(db, run, row['claim_id']) for row in db.execute('SELECT claim_id FROM h_claims WHERE run_id=? AND claim_id!=?', (run, cid))]):
            if other['claim_id'] == cid:
                continue
            if (other['tour_code'] == claim['tour_code'] or other['input'].get('replaces_claim_id') == cid
                    or claim['input'].get('replaces_claim_id') == other['claim_id']):
                claim['duplicates'].append({'claim_id': other['claim_id'], 'reason': 'Same tour or explicit replacement; compare evidence before deciding.'})
        known = {item['claim_id'] for item in claim['duplicates']}
        for peer in claim.get('related_claim_ids', []):
            if peer not in known:
                claim['duplicates'].append({'claim_id': peer,
                    'reason': 'Related received claim; replacement evidence is reconciled across submissions.'})
        if self.payment_workflow:
            claim.update(self.payment_claim_status(db, claim))
            claim['handoff'] = claim.get('payment_status', claim['handoff'])
        if full:
            claim['documents'] = self._documents(db, run, cid, claim['revision'])
            revisions, previous = [], None
            for row in db.execute('SELECT * FROM h_revisions WHERE run_id=? AND claim_id=? ORDER BY revision', (run, cid)):
                value = json.loads(row['payload'])
                validation = db.execute('SELECT result FROM h_validations WHERE run_id=? AND claim_id=? AND revision=? AND context_digest=?',
                    (run, cid, row['revision'], value['source_versions']['context_digest'])).fetchone()
                value.update(revision=row['revision'], created_at=row['created_at'], calculation=json.loads(validation['result']) if validation else None)
                value['changes'] = [{'field': field, 'before': previous.get(field), 'after': value['input'].get(field)}
                    for field in sorted(set(previous or {}) | set(value['input']))
                    if previous is not None and field not in ('input_fingerprint', 'citations') and previous.get(field) != value['input'].get(field)]
                previous = value['input']
                revisions.append(value)
            claim['revisions'] = revisions
            claim['changes'] = revisions[-1]['changes'] if revisions else []
            claim['candidates'] = [{k: row[k] for k in ('candidate_id', 'revision_token', 'configuration_version', 'state', 'created_at')}
                for row in db.execute('SELECT * FROM app_reprocess_candidates WHERE run_id=? AND claim_id=? ORDER BY created_at DESC', (run, cid))]
        return claim

    def queue_view(self, user, run_id=None):
        require_role(user, 'finance')
        queue = self.harness.queue(user.principal, run_id)
        with self._tx() as db:
            queue['claims'] = [self._enrich(db, queue['run_id'], c, family=queue['claims']) for c in queue['claims']]
        queue['identity_mode'] = 'local password account'
        return queue

    def claim_view(self, user, run_id, claim_id):
        require_role(user, 'finance')
        with self._tx() as db:
            value = self._enrich(db, run_id, self._claim(db, run_id, claim_id), full=True)
        value['timeline'] = self.timeline(user, run_id, claim_id)
        return value

    def timeline(self, user, run_id, claim_id):
        require_role(user, 'finance')
        with self._tx() as db:
            self._claim(db, run_id, claim_id)
        rows = self.harness.audit(user.principal, run_id)
        return [{**row, 'metadata': {k: v for k, v in row['metadata'].items() if k != 'claim_ids'}}
                for row in rows if claim_id in row['metadata'].get('claim_ids', [])]

    def document_manifest(self, user, run_id, claim_id, expected_revision):
        require_role(user, 'finance')
        with self._tx() as db:
            claim = self._claim(db, run_id, claim_id)
            self._expect(claim, expected_revision)
            return {'revision_token': claim['revision_token'], 'documents': self._documents(db, run_id, claim_id, claim['revision'])}

    def document_content(self, user, document_id, expected_digest):
        require_role(user, 'finance')
        with self._tx() as db:
            row = db.execute('SELECT * FROM app_documents WHERE document_id=?', (document_id,)).fetchone()
            if row is None:
                raise WorkflowError('DOCUMENT_NOT_FOUND')
            current = self._claim(db, row['run_id'], row['claim_id'])
            if current['revision'] != row['revision'] or expected_digest != row['digest']:
                raise WorkflowError('STALE_DOCUMENT')
            if row['state'] not in ('Available', 'Replaced'):
                raise WorkflowError('DOCUMENT_UNAVAILABLE')
            return {**{k: row[k] for k in ('document_id', 'digest', 'name', 'kind')}, **json.loads(row['payload'])}

    @staticmethod
    def _expect(claim, token):
        if type(token) is not str or token != claim['revision_token']:
            raise WorkflowError('STALE_REVISION')

    def _flag_snapshot(self, db, user, run_id, claim_id, expected_revision, document_id=None, locator=None):
        current = self._claim(db, run_id, claim_id)
        self._expect(current, expected_revision)
        context = self.harness._context(db, run_id)
        source = db.execute('SELECT source_json FROM app_sources WHERE run_id=? AND claim_id=? AND revision=?', (run_id, claim_id, current['revision'])).fetchone()
        provenance = db.execute('SELECT payload FROM app_revision_provenance WHERE run_id=? AND claim_id=? AND revision=?', (run_id, claim_id, current['revision'])).fetchone()
        if provenance is None and current['revision'] == 1:
            provenance = db.execute('SELECT payload FROM app_run_provenance WHERE run_id=?', (run_id,)).fetchone()
        provenance = json.loads(provenance['payload']) if provenance else {}
        doc, summary = None, None
        if locator and not document_id:
            raise WorkflowError('DOCUMENT_NOT_FOUND')
        if document_id:
            doc = db.execute('SELECT * FROM app_documents WHERE document_id=? AND run_id=? AND claim_id=? AND revision=?', (document_id, run_id, claim_id, current['revision'])).fetchone()
            if doc is None:
                raise WorkflowError('DOCUMENT_NOT_FOUND')
            blocks = [b for p in json.loads(doc['payload'])['pages'] for b in p['blocks']]
            block = next((b for b in blocks if b['locator'] == locator), None) if locator else next(iter(blocks), None)
            if locator and block is None:
                raise WorkflowError('DOCUMENT_NOT_FOUND')
            locator = block['locator'] if block else None
            summary = block['text'][:500] if block else None
        calc = current['calculation'] or {}
        return {'run_id': run_id, 'claim_id': claim_id, 'revision': current['revision'], 'revision_token': current['revision_token'],
            'material_fingerprint': current['material_fingerprint'], 'context_digest': fingerprint(context),
            'source_digest': fingerprint(json.loads(source['source_json'])) if source else None,
            'configuration_version': provenance.get('configuration_version', 'unavailable'),
            'manual_fields': current['manual_fields'], 'original_classification': calc.get('status', 'Unvalidated'), 'assessment': assessment(current), 'workflow_state': current['state'],
            'claimed_amount': calc.get('claimed_amount', current['input'].get('claimed_amount')), 'calculated_amount': calc.get('calculated_amount'),
            'document_id': document_id or None, 'document_digest': doc['digest'] if doc else None,
            'locator': locator or None, 'source_summary': summary,
            'provenance': {k: provenance.get(k) for k in ('extractor', 'source_sha256', 'code_sha256', 'provider_configuration_sha256')}}

    def prepare_review(self, user, body):
        require_role(user, 'finance')
        run, cid, key = body.get('run_id'), body.get('claim_id'), body.get('operation_key')
        with self._tx() as db:
            op = reserve_operation(db, key, 'POC_PREPARE', user.actor_id, {'run_id': run, 'claim_ids': [cid]}, body)
            replay = self.harness._replay(op)
            if replay is not None:
                return replay
            current = self._claim(db, run, cid)
            self._expect(current, body.get('expected_revision'))
            existing = db.execute("SELECT b.batch_id FROM h_batches b JOIN h_members m ON b.batch_id=m.batch_id WHERE m.run_id=? AND m.claim_id=? AND m.revision=? AND b.state='AwaitingApproval'", (run, cid, current['revision'])).fetchone()
            if existing:
                batch = self.harness._batch(db, existing['batch_id'])
                self.harness._fresh(db, batch)
                if batch['created_by'] != user.actor_id or len(batch['members']) != 1:
                    raise WorkflowError('CLAIM_ALREADY_BATCHED')
            else:
                if current['reconciliation_required']:
                    raise WorkflowError('RECONCILIATION_REQUIRED')
                calc = current['calculation']
                if current['state'] not in ('ReviewReady', 'Superseded') or not calc or calc['calculated_amount'] is None:
                    raise WorkflowError('CLAIM_NOT_READY')
                active = db.execute("SELECT 1 FROM h_batches b JOIN h_members m ON b.batch_id=m.batch_id WHERE m.run_id=? AND m.claim_id=? AND m.revision=? AND b.state NOT IN ('Returned','Rejected','Stale','Reconciled')", (run, cid, current['revision'])).fetchone()
                if active:
                    raise WorkflowError('CLAIM_ALREADY_BATCHED')
                bid = 'batch-' + fingerprint([key, user.actor_id, run, cid])[:24]
                batch = {'batch_id': bid, 'run_id': run, 'members': [{k: current[k] for k in ('claim_id', 'tour_code', 'revision', 'material_fingerprint')} | {
                    'claimed_amount': calc['claimed_amount'], 'calculated_amount': calc['calculated_amount'], 'currency': 'SGD'}],
                    'totals': {'SGD': calc['calculated_amount']}, 'context': current['source_versions'],
                    'template_version': SYNTHETIC_TEMPLATE['version'], 'created_by': user.actor_id, 'created_at': _now()}
                batch['digest'] = fingerprint(batch)
                db.execute('INSERT INTO h_batches VALUES(?,?,?,?,?,?,?,?)', (bid, run, batch['digest'], canonical(batch), 'AwaitingApproval', None, None, batch['created_at']))
                db.execute('INSERT INTO h_members VALUES(?,?,?,?)', (bid, run, cid, current['revision']))
                self.harness._state(db, run, cid, 'AwaitingApproval')
                self._audit(db, run, 'CREATE_BATCH', user, {'claim_ids': [cid], 'batch_id': bid, 'snapshot_digest': batch['digest']})
                batch = self.harness._batch(db, bid)
            result = {'batch': batch, 'claim': self._enrich(db, run, self._claim(db, run, cid), full=True)}
            finish_operation(db, key, result)
            return result

    def _return_in_transaction(self, db, user, run_id, claim_id, expected_revision, reason):
        require_role(user, 'finance')
        if reason not in REASONS:
            raise WorkflowError('REASON_REQUIRED')
        current = self._claim(db, run_id, claim_id)
        self._expect(current, expected_revision)
        if current['state'] in ('Approved', 'Exported', 'Rejected', 'Returned') or current['reconciliation_required']:
            raise WorkflowError('ALREADY_REVIEWED')
        self.harness._invalidate(db, run_id, [claim_id])
        self.harness._state(db, run_id, claim_id, 'Returned')
        self._audit(db, run_id, 'RETURN', user, {'claim_ids': [claim_id], 'revision': current['revision'], 'reason_code': reason})
        return self._enrich(db, run_id, self._claim(db, run_id, claim_id), full=True)

    def return_review(self, user, body):
        require_role(user, 'finance')
        run, cid, key = body.get('run_id'), body.get('claim_id'), body.get('operation_key')
        with self._tx() as db:
            op = reserve_operation(db, key, 'POC_RETURN', user.actor_id, {'run_id': run, 'claim_ids': [cid]}, body)
            replay = self.harness._replay(op)
            if replay is not None:
                return replay
            result = {'claim': self._return_in_transaction(db, user, run, cid, body.get('expected_revision'), body.get('reason_code'))}
            finish_operation(db, key, result)
            return result

    def review_decision(self, user, body):
        require_role(user, 'finance')
        if body.get('decision') != 'approve' or body.get('consent') is not True:
            raise WorkflowError('CONSENT_REQUIRED')
        key = body.get('operation_key')
        with self._tx() as db:
            batch = self.harness._batch(db, body.get('batch_id'))
            scope = {'run_id': batch['run_id'], 'claim_ids': [m['claim_id'] for m in batch['members']], 'batch_id': batch['batch_id'], 'digest': body.get('digest')}
            op = reserve_operation(db, key, 'POC_DECISION', user.actor_id, scope, body)
            replay = self.harness._replay(op)
            if replay is not None:
                return replay
        return self._finish_decision(user, key, scope)

    @staticmethod
    def _matching_child(child, user, scope, kind, *, complete=True):
        request = {'batch_id': scope['batch_id'], 'digest': scope['digest']}
        if kind == 'DECIDE':
            request.update(decision='approve', consent=True, reason_code=None)
        else:
            request['template_version'] = SYNTHETIC_TEMPLATE['version']
        return bool(child and child['kind'] == kind and child['actor_id'] == user.actor_id
                    and child['request_fingerprint'] == fingerprint(request)
                    and (not complete or child['status'] == 'Complete'))

    def _finish_decision(self, user, key, scope):
        try:
            self.harness.decide(scope['batch_id'], scope['digest'], 'approve', True, None, user.principal, key + ':approve')
        except WorkflowError as error:
            # An interrupted parent can resume only an already recorded matching
            # child approval; no fresh consent is inferred from a failed request.
            with self._tx() as db:
                try:
                    child = get_operation(db, key + ':approve')
                except WorkflowError:
                    finish_operation(db, key, {'error': str(error)}, 'Failed')
                    child = None
                failed = not self._matching_child(child, user, scope, 'DECIDE')
                if failed and child is not None:
                    finish_operation(db, key, {'error': str(error)}, 'Failed')
            if failed:
                raise error
        export_error = None
        try:
            with self._tx() as db:
                try:
                    child = get_operation(db, key + ':export')
                except WorkflowError as error:
                    if str(error) != 'OPERATION_NOT_FOUND':
                        raise
                    child = None
                if child and not self._matching_child(child, user, scope, 'EXPORT', complete=False):
                    raise WorkflowError('OPERATION_CONFLICT')
            if child and child['status'] != 'Complete':
                recovery = self.harness.recover_export(key + ':export', user.principal, self.export_dir)
                if recovery['status'] != 'Complete':
                    raise WorkflowError('EXPORT_OUTCOME_UNKNOWN')
            else:
                self.harness.export(scope['batch_id'], scope['digest'], user.principal, key + ':export', self.export_dir)
        except WorkflowError as error:
            export_error = str(error)
        with self._tx() as db:
            batch = self.harness._batch(db, scope['batch_id'])
            current = self._enrich(db, scope['run_id'], self._claim(db, scope['run_id'], scope['claim_ids'][0]), full=True)
            result = {'batch': batch, 'claim': current, 'handoff': current['handoff'], 'export_error': export_error}
            finish_operation(db, key, result, 'OutcomeUnknown' if export_error else 'Complete')
            return result

    def recover_operation(self, user, body):
        require_role(user, 'finance')
        key = text(body.get('operation_key'), maximum=256)
        op = self.operation_view(user, key)
        if op['kind'] != 'POC_DECISION':
            raise WorkflowError('INVALID_REQUEST')
        if op['status'] == 'Complete':
            return op['result']
        if op['status'] == 'Failed':
            raise WorkflowError('REQUEST_REJECTED')
        # Approval must already exist; recovery cannot manufacture consent.
        with self._tx() as db:
            child = get_operation(db, key + ':approve')
            if not self._matching_child(child, user, op['scope'], 'DECIDE'):
                raise WorkflowError('OUTCOME_UNKNOWN')
        return self._finish_decision(user, key, op['scope'])

    def validate_review(self, user, body):
        require_role(user, 'finance')
        return {'claim': self.harness.validate_revision(body.get('run_id'), body.get('claim_id'), body.get('expected_revision'), user.principal, body.get('operation_key'))}

    def adopt_candidate(self, user, body):
        require_role(user, 'finance')
        key = body.get('operation_key')
        with self._tx() as db:
            row = db.execute('SELECT * FROM app_reprocess_candidates WHERE candidate_id=?', (body.get('candidate_id'),)).fetchone()
            if row is None:
                raise WorkflowError('CANDIDATE_NOT_FOUND')
            run, cid = row['run_id'], row['claim_id']
            op = reserve_operation(db, key, 'POC_ADOPT', user.actor_id, {'run_id': run, 'claim_ids': [cid]}, body)
            replay = self.harness._replay(op)
            if replay is not None:
                return replay
            current = self._claim(db, run, cid)
            self._expect(current, body.get('expected_revision'))
            source = db.execute('SELECT source_json FROM app_sources WHERE run_id=? AND claim_id=? AND revision=?', (run, cid, current['revision'])).fetchone()
            context = self.harness._context(db, run)
            if (row['state'] != 'Pending' or row['revision_token'] != current['revision_token']
                    or row['context_digest'] != fingerprint(context) or not source
                    or row['source_digest'] != fingerprint(json.loads(source['source_json']))):
                raise WorkflowError('CANDIDATE_STALE')
            safe_source = json.loads(source['source_json'])
            candidate = json.loads(row['payload'])['input']
            # Registered local runners may copy safe source facts only. Money,
            # identity and references supplied by a browser never enter here.
            for field in MODEL_FIELDS:
                if canonical(candidate.get(field)) != canonical(safe_source.get(field)):
                    raise WorkflowError('CANDIDATE_STALE')
            value = deepcopy(current['input'])
            for field in MODEL_FIELDS:
                if field not in current['manual_fields']:
                    value[field] = candidate.get(field)
            value['citations'] = [c for c in value.get('citations', []) if c['field'] in current['manual_fields']]
            value['citations'] += [c for c in safe_source.get('citations', []) if c['field'] not in current['manual_fields']]
            source_issues = set(safe_source.get('issues', []))
            manually_resolved = {'rooming_guests': {'MISSING_ROOMING_TOTAL', 'CONFLICTING_ROOMING_TOTALS', 'AI_MISSING_ROOMING_GUESTS'}, 'scheduled_departure': {'MISSING_SCHEDULED_DEPARTURE', 'CONFLICTING_SCHEDULED_DEPARTURE', 'AI_MISSING_SCHEDULED_DEPARTURE'}, 'claimed_amount': {'MISSING_CLAIMED_AMOUNT', 'CONFLICTING_CLAIMED_AMOUNTS', 'AI_MISSING_CLAIMED_AMOUNT'}}
            for field in current['manual_fields']:
                source_issues -= manually_resolved.get(field, set())
            resolved = {'MODEL_EXTRACTION_FAILED', 'AI_MISSING_ROOMING_GUESTS', 'AI_MISSING_SCHEDULED_DEPARTURE', 'AI_MISSING_CLAIMED_AMOUNT'}
            value['issues'] = sorted(source_issues | (set(value.get('issues', [])) - resolved))
            self.harness._invalidate(db, run, [cid])
            self.harness._append_revision(db, run, cid, value, context, user.principal, 'EVIDENCE_CORRECTION', manual_fields=current['manual_fields'])
            revision = current['revision'] + 1
            db.execute('INSERT INTO app_sources VALUES(?,?,?,?)', (run, cid, revision, source['source_json']))
            self._store_documents(db, run, cid, revision, safe_source)
            job_id = json.loads(row['payload']).get('job_id')
            provenance = {'configuration_version': row['configuration_version'], 'extractor': row['configuration_version'],
                'source_sha256': row['source_digest'], 'context_digest': row['context_digest'], 'job_id': job_id,
                'configuration_digest': self._configuration(db, row['configuration_version'])['configuration_digest']}
            db.execute('INSERT INTO app_revision_provenance VALUES(?,?,?,?)', (run, cid, revision, canonical(provenance)))
            inputs = [self._claim(db, run, r['claim_id'])['input'] for r in db.execute('SELECT claim_id FROM h_claims WHERE run_id=? ORDER BY rowid', (run,))]
            calculated = next(c for c in calculate_batch(inputs, context['policy']) if c['claim_id'] == cid)
            if (context.get('policy_approved') is not True or context.get('currency') != 'SGD'
                    or context.get('rounding') != 'exact_cents' or context.get('applicability') != 'pack_bound'):
                calculated.update(status='PolicyBlocked', calculated_amount=None, delta=None, line_items=[], reasons=['POLICY_AUTHORITY_REQUIRED'])
            db.execute('INSERT INTO h_validations VALUES(?,?,?,?,?)', (run, cid, revision, fingerprint(context), canonical(calculated)))
            self.harness._state(db, run, cid, calculated['status'])
            db.execute("UPDATE app_reprocess_candidates SET state='Adopted' WHERE candidate_id=?", (row['candidate_id'],))
            self._audit(db, run, 'CANDIDATE_ADOPTED', user, {'claim_ids': [cid], 'candidate_id': row['candidate_id'], 'revision': revision})
            result = {'claim': self._enrich(db, run, self._claim(db, run, cid), full=True)}
            finish_operation(db, key, result)
            return result

    def _checked_export(self, db, user, batch, digest):
        self.harness._batch_scope(user.principal, 'read', batch)
        self.harness._fresh(db, batch)
        row = db.execute("SELECT * FROM h_exports WHERE batch_id=? AND status='Complete'", (batch['batch_id'],)).fetchone()
        if not row or digest != batch['digest']:
            raise WorkflowError('EXPORT_INTEGRITY')
        path = Path(row['path']).resolve()
        if path.parent != self.export_dir or not path.is_file():
            raise WorkflowError('EXPORT_INTEGRITY')
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != row['file_digest']:
            raise WorkflowError('EXPORT_INTEGRITY')
        validate_workbook(data, batch, batch['approval'], SYNTHETIC_TEMPLATE)
        return data

    def export_artifact(self, user, batch_id, digest):
        require_role(user, 'finance')
        with self._tx() as db:
            return self._checked_export(db, user, self.harness._batch(db, batch_id), digest)

    def export_selection(self, user, body):
        """Download existing approvals as a report; never approve or re-export batches."""
        from .reviewed_export import build_reviewed_workbook
        require_role(user, 'finance')
        selections = body.get('claims')
        if type(selections) is not list or not 1 <= len(selections) <= 1000:
            raise WorkflowError('INVALID_REQUEST')
        seen, checked, records = set(), {}, []
        with self._tx() as db:
            for selection in selections:
                keys = {'run_id', 'claim_id', 'expected_revision', 'batch_id', 'digest'}
                if type(selection) is not dict or set(selection) != keys:
                    raise WorkflowError('INVALID_REQUEST')
                item = {key: text(selection[key], maximum=256) for key in keys}
                identity = (item['run_id'], item['claim_id'])
                if identity in seen:
                    raise WorkflowError('INVALID_REQUEST')
                seen.add(identity)
                batch = self.harness._batch(db, item['batch_id'])
                self.harness._batch_scope(user.principal, 'read', batch)
                if batch['run_id'] != item['run_id'] or batch['digest'] != item['digest']:
                    raise WorkflowError('EXPORT_INTEGRITY')
                member = next((m for m in batch['members'] if m['claim_id'] == item['claim_id']), None)
                if member is None:
                    raise WorkflowError('EXPORT_INTEGRITY')
                current = self._claim(db, *identity)
                if current['revision_token'] != item['expected_revision']:
                    raise WorkflowError('STALE_REVISION')
                self.harness._fresh(db, batch)
                if current['reconciliation_required']:
                    raise WorkflowError('RECONCILIATION_REQUIRED')
                if not batch['approval']:
                    raise WorkflowError('APPROVAL_REQUIRED')
                if batch['state'] not in ('Exported', 'ImportConfirmed', 'PaymentReleaseConfirmed'):
                    raise WorkflowError('EXPORT_OUTCOME_UNKNOWN')
                if batch['batch_id'] not in checked:
                    self._checked_export(db, user, batch, item['digest'])
                    checked[batch['batch_id']] = batch
                records.append((batch, member))
            return build_reviewed_workbook(records)
