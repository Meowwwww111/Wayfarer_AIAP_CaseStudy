"""Entitlements, payment instructions and confirmed money movements are distinct.

All writes are atomic with operation replay. No operation sends money or contacts
Accounting. Unknown legacy exports require explicit evidence before adjustment.
"""
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo
import hashlib
import json
import re

from .common import require_role, text
from .settlement_exports import workbook
from poc.wayfarer_workflow.harness import _now
from poc.wayfarer_workflow.operations import reserve_operation, finish_operation
from poc.wayfarer_workflow.store import WorkflowError, canonical, fingerprint

LIVE = ('Approved', 'Reserved', 'Exported', 'Imported', 'InProgress', 'Unknown', 'CancellationRequired', 'LegacyUnconfirmed')
UNCERTAIN = ('InProgress', 'Unknown', 'CancellationRequired', 'LegacyUnconfirmed')
MONEY_EVENTS = {'PAYMENT': 1, 'RECOVERY': -1, 'PAYMENT_REVERSAL': -1, 'RECOVERY_REVERSAL': 1}


def cents(value, *, positive=False):
    if type(value) is not str or not re.fullmatch(r'(?:0|[1-9][0-9]{0,8})\.[0-9]{2}', value):
        raise WorkflowError('INVALID_AMOUNT')
    result = int(Decimal(value) * 100)
    if positive and not result:
        raise WorkflowError('INVALID_AMOUNT')
    return result


def money(value):
    return format(Decimal(value) / 100, '.2f')


def identifier(value):
    value = text(value, maximum=160)
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,159}', value):
        raise WorkflowError('INVALID_REQUEST')
    return value


def event_date(value):
    try:
        if type(value) is not str or len(value) != 10:
            raise ValueError()
        date.fromisoformat(value)
    except ValueError:
        raise WorkflowError('INVALID_DATE') from None
    return value


class SettlementMixin:
    @staticmethod
    def initialize_settlements(db, enabled=False):
        db.execute('CREATE TABLE IF NOT EXISTS pay_settings(singleton INTEGER PRIMARY KEY,enabled INTEGER NOT NULL)')
        db.execute('INSERT OR IGNORE INTO pay_settings VALUES(1,?)', (int(enabled),))
        if enabled:
            db.execute('UPDATE pay_settings SET enabled=1 WHERE singleton=1')
        db.execute('''CREATE TABLE IF NOT EXISTS pay_entitlements(
            approval_id TEXT PRIMARY KEY,family_id TEXT NOT NULL,run_id TEXT NOT NULL,claim_id TEXT NOT NULL,
            material TEXT NOT NULL,amount INTEGER NOT NULL,actor TEXT NOT NULL,created_at TEXT NOT NULL)''')
        db.execute('''CREATE TABLE IF NOT EXISTS pay_instructions(
            instruction_id TEXT PRIMARY KEY,family_id TEXT NOT NULL,approval_id TEXT NOT NULL,
            direction TEXT NOT NULL,kind TEXT NOT NULL,amount INTEGER NOT NULL,state TEXT NOT NULL,
            payment_run TEXT,legacy_batch TEXT,created_at TEXT NOT NULL)''')
        db.execute('''CREATE TABLE IF NOT EXISTS pay_events(
            event_id TEXT PRIMARY KEY,instruction_id TEXT NOT NULL,family_id TEXT NOT NULL,
            kind TEXT NOT NULL,amount INTEGER NOT NULL,reference TEXT NOT NULL UNIQUE,event_date TEXT NOT NULL,
            reverses TEXT,actor TEXT NOT NULL,note TEXT NOT NULL,created_at TEXT NOT NULL)''')
        db.execute('''CREATE TABLE IF NOT EXISTS pay_runs(
            run_id TEXT PRIMARY KEY,pay_date TEXT NOT NULL,cutoff TEXT NOT NULL,slot INTEGER NOT NULL,
            digest TEXT NOT NULL,snapshot TEXT NOT NULL,payments BLOB NOT NULL,recoveries BLOB NOT NULL,
            created_at TEXT NOT NULL)''')
        db.execute('CREATE TABLE IF NOT EXISTS pay_tour_dates(tour_code TEXT,claimant TEXT,end_date TEXT NOT NULL,source_digest TEXT NOT NULL,PRIMARY KEY(tour_code,claimant))')
        db.execute('CREATE TABLE IF NOT EXISTS pay_approval_snapshots(approval_id TEXT PRIMARY KEY,payload TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS pay_legacy(batch_id TEXT PRIMARY KEY,imported_at TEXT NOT NULL)')

    def configure_payment_tour_dates(self, assignments, source_digest):
        """Host-only tracking metadata from the configured trusted reference export."""
        if not re.fullmatch(r'[a-f0-9]{64}', source_digest):
            raise WorkflowError('INVALID_SOURCE')
        with self._tx() as db:
            for tour, row in assignments.items():
                end, claimant = row.get('end_date'), row.get('tour_leader_id')
                if not end or not claimant:
                    continue
                event_date(end)
                if row.get('start_date') and date.fromisoformat(row['start_date']) > date.fromisoformat(end):
                    raise WorkflowError('INVALID_DATE')
                db.execute('INSERT OR REPLACE INTO pay_tour_dates VALUES(?,?,?,?)', (tour, claimant, end, source_digest))

    @staticmethod
    def _family_id(claim):
        value = claim['input']
        if not value.get('tour_code') or not value.get('tour_leader_id'):
            return 'unresolved-' + fingerprint([claim['claim_id'], claim['source_versions']])[:24]
        return 'family-' + fingerprint([value['tour_code'], value['tour_leader_id'], 'SGD'])[:24]

    def _payment_families(self, db):
        if self._intake_session(db):
            rows = db.execute('SELECT run_id,claim_id FROM app_intake_arrivals').fetchall()
        else:
            archived = self._archived_preloads(db)
            rows = [r for r in db.execute('SELECT run_id,claim_id FROM h_claims') if (r['run_id'], r['claim_id']) not in archived]
        families = {}
        for row in rows:
            claim = self._claim(db, row['run_id'], row['claim_id'])
            claim['run_id'] = row['run_id']
            fid = self._family_id(claim)
            families.setdefault(fid, []).append(claim)
        return families

    @staticmethod
    def _family_material(claims):
        return fingerprint(sorted((c['run_id'], c['claim_id'], c['material_fingerprint'],
                                   c['source_versions'], c['calculation']) for c in claims))

    @staticmethod
    def _net(db, fid):
        return sum(MONEY_EVENTS.get(r['kind'], 0) * r['amount'] for r in
                   db.execute('SELECT kind,amount FROM pay_events WHERE family_id=?', (fid,)))

    @staticmethod
    def _remaining(db, instruction):
        base = 'PAYMENT' if instruction['direction'] == 'payment' else 'RECOVERY'
        paid = sum((1 if r['kind'] == base else -1) * r['amount'] for r in
                   db.execute('SELECT kind,amount FROM pay_events WHERE instruction_id=? AND kind IN (?,?)',
                              (instruction['instruction_id'], base, base + '_REVERSAL')))
        return max(0, instruction['amount'] - paid)

    def _import_legacy_payments(self, db):
        for row in db.execute('SELECT b.* FROM h_batches b JOIN h_exports e ON e.batch_id=b.batch_id WHERE NOT EXISTS (SELECT 1 FROM pay_legacy p WHERE p.batch_id=b.batch_id)').fetchall():
            snapshot = json.loads(row['snapshot'])
            for member in snapshot['members']:
                amount = cents(member['calculated_amount'])
                if not amount:
                    continue
                claim = self._claim(db, row['run_id'], member['claim_id'])
                fid = self._family_id(claim)
                aid = 'legacy-' + fingerprint([row['batch_id'], member['claim_id']])[:24]
                iid = aid + '-instruction'
                db.execute('INSERT OR IGNORE INTO pay_entitlements VALUES(?,?,?,?,?,?,?,?)',
                           (aid, fid, row['run_id'], member['claim_id'], 'legacy-unconfirmed', amount,
                            'legacy-finance-approval', row['created_at']))
                db.execute('INSERT OR IGNORE INTO pay_approval_snapshots VALUES(?,?)', (aid, canonical({'legacy_batch': row['batch_id'], 'member': member, 'approval': json.loads(row['approval']) if row['approval'] else None})))
                db.execute('INSERT OR IGNORE INTO pay_instructions VALUES(?,?,?,?,?,?,?,?,?,?)',
                           (iid, fid, aid, 'payment', 'original', amount, 'LegacyUnconfirmed', None, row['batch_id'], row['created_at']))
                released = db.execute("SELECT * FROM h_downstream WHERE batch_id=? AND event='PAYMENT_RELEASE_CONFIRMED' ORDER BY sequence LIMIT 1", (row['batch_id'],)).fetchone()
                if released:
                    ref = 'legacy:' + fingerprint([row['batch_id'], member['claim_id'], released['evidence_ref']])
                    db.execute('INSERT OR IGNORE INTO pay_events VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                               (aid + '-paid', iid, fid, 'PAYMENT', amount, ref, released['recorded_at'][:10], None,
                                released['actor_id'], 'Migrated recorded payment-release evidence: ' + released['evidence_ref'], _now()))
                    db.execute("UPDATE pay_instructions SET state='Completed' WHERE instruction_id=?", (iid,))
            db.execute('INSERT INTO pay_legacy VALUES(?,?)', (row['batch_id'], _now()))

    @staticmethod
    def _suspend(db, instruction):
        if instruction['state'] in ('Approved', 'Reserved'):
            state = 'Cancelled'
        elif instruction['state'] in ('Exported', 'Imported', 'InProgress', 'Unknown'):
            state = 'CancellationRequired'
        else:
            return
        db.execute('UPDATE pay_instructions SET state=? WHERE instruction_id=?', (state, instruction['instruction_id']))

    def _sync_payments(self, db):
        self._import_legacy_payments(db)
        families = self._payment_families(db)
        for fid, claims in families.items():
            material = self._family_material(claims)
            instructions = db.execute('SELECT i.*,a.material FROM pay_instructions i JOIN pay_entitlements a ON a.approval_id=i.approval_id WHERE i.family_id=?', (fid,)).fetchall()
            for instruction in instructions:
                if instruction['state'] in LIVE and instruction['material'] != material:
                    self._suspend(db, instruction)
            approval = db.execute('SELECT * FROM pay_entitlements WHERE family_id=? ORDER BY rowid DESC LIMIT 1', (fid,)).fetchone()
            if approval and approval['material'] == material:
                balance = approval['amount'] - self._net(db, fid)
                active = db.execute('SELECT * FROM pay_instructions WHERE family_id=?', (fid,)).fetchall()
                for direction, limit in (('payment', max(balance, 0)), ('recovery', max(-balance, 0))):
                    pending = [r for r in active if r['direction'] == direction and r['state'] in LIVE]
                    if sum(self._remaining(db, r) for r in pending) > limit:
                        for instruction in pending:
                            self._suspend(db, instruction)
        # Rebuild unaffected, unissued rows when another row invalidates a frozen run.
        for run in db.execute('SELECT run_id,snapshot FROM pay_runs').fetchall():
            items = json.loads(run['snapshot'])['instructions']
            if any(self._run_member_stale(db, item) for item in items):
                db.execute("UPDATE pay_instructions SET state='Approved',payment_run=NULL WHERE payment_run=? AND state='Reserved'", (run['run_id'],))
        return families

    def _payment_account(self, db, fid, claims):
        material = self._family_material(claims)
        active = [c for c in claims if c['calculation'] and c['calculation']['status'] != 'Superseded']
        selected = active[0] if len(active) == 1 else None
        valid = (selected and selected['calculation']['status'] == 'ReviewReady'
                 and selected['state'] not in ('Returned', 'Rejected', 'ExtractedUnverified')
                 and not fid.startswith('unresolved-'))
        approvals = [dict(r) for r in db.execute('SELECT * FROM pay_entitlements WHERE family_id=? ORDER BY rowid', (fid,))]
        instructions = [dict(r) for r in db.execute('SELECT * FROM pay_instructions WHERE family_id=? ORDER BY rowid', (fid,))]
        events = [dict(r) for r in db.execute('SELECT * FROM pay_events WHERE family_id=? ORDER BY rowid', (fid,))]
        net = self._net(db, fid)
        proposed = cents(selected['calculation']['calculated_amount']) if valid else None
        blockers = [] if valid else ['CLAIM_REVIEW_REQUIRED']
        if any(i['state'] in UNCERTAIN for i in instructions):
            blockers.append('ACCOUNTING_CONFIRMATION_REQUIRED')
        pending = {d: sum(self._remaining(db, i) for i in instructions if i['direction'] == d and i['state'] in LIVE) for d in ('payment', 'recovery')}
        delta = proposed - net if proposed is not None else None
        payment = max(0, delta - pending['payment']) if delta is not None else 0
        recovery = max(0, -delta - pending['recovery']) if delta is not None else 0
        token = fingerprint([material, approvals, instructions, events])
        last = approvals[-1] if approvals else None
        for i in instructions:
            i['remaining'] = money(self._remaining(db, i))
            i['amount'] = money(i['amount'])
        for e in events:
            e['amount'] = money(e['amount'])
        for a in approvals:
            a['amount'] = money(a['amount'])
        gross_paid = sum(int(Decimal(e['amount']) * 100) * (1 if e['kind'] == 'PAYMENT' else -1) for e in events if e['kind'] in ('PAYMENT', 'PAYMENT_REVERSAL'))
        recovered = gross_paid - net
        timing = db.execute('SELECT * FROM pay_tour_dates WHERE tour_code=? AND claimant=?',
                            (claims[0]['tour_code'], claims[0]['input']['tour_leader_id'])).fetchone()
        trip_end = timing['end_date'] if timing else None
        elapsed = max(0, (datetime.now(ZoneInfo('Asia/Singapore')).date() - date.fromisoformat(trip_end)).days) if trip_end else None
        latest_payment = max((e['event_date'] for e in events if e['kind'] == 'PAYMENT'), default=None)
        return {'family_id': fid, 'tour_code': claims[0]['tour_code'], 'claimant': claims[0]['input']['tour_leader_id'],
                'trip_end_date': trip_end, 'days_since_trip_end': elapsed, 'latest_payment_date': latest_payment,
                'timing_source': 'tour_assignments.csv:end_date' if timing else None,
                'claim_ids': [c['claim_id'] for c in claims], 'active_claim_id': selected['claim_id'] if selected else None,
                'active_run_id': selected['run_id'] if selected else None, 'token': token, 'material': material,
                'proposed_entitlement': money(proposed) if proposed is not None else None,
                'approved_entitlement': last['amount'] if last else None,
                'paid': money(gross_paid), 'recovered': money(recovered), 'net_paid': money(net),
                'balance': money(delta) if delta is not None else None,
                'approved_balance': money(cents(last['amount']) - net) if last else None,
                'pending_payment': money(pending['payment']), 'pending_recovery': money(pending['recovery']),
                'new_payment': money(payment), 'new_recovery': money(recovery), 'blockers': blockers,
                'approval_current': bool(last and last['material'] == material),
                'instructions': instructions, 'events': events, 'approvals': approvals}

    def payments_view(self, user):
        require_role(user, 'finance')
        with self._tx() as db:
            families = self._sync_payments(db)
            accounts = [self._payment_account(db, fid, claims) for fid, claims in families.items()]
            runs = []
            for row in db.execute('SELECT run_id,pay_date,cutoff,slot,digest,snapshot,created_at FROM pay_runs ORDER BY rowid DESC'):
                run = dict(row)
                run['snapshot'] = json.loads(run['snapshot'])
                run['stale'] = any(self._run_member_stale(db, item) for item in run['snapshot']['instructions'])
                runs.append(run)
            return {'accounts': accounts, 'runs': runs, 'timezone': 'Asia/Singapore', 'monthly_runs': 2,
                    'notice': 'Local reconciliation workbooks. Accounting import layout is not yet certified. Confirmations record evidence; they do not transfer money.'}

    def approve_settlement(self, user, body):
        require_role(user, 'finance')
        if body.get('consent') is not True:
            raise WorkflowError('CONSENT_REQUIRED')
        fid = identifier(body.get('family_id'))
        with self._tx() as db:
            op = reserve_operation(db, body.get('operation_key'), 'SETTLEMENT_APPROVE', user.actor_id, {'family_id': fid}, body)
            if not op['new']:
                return self.harness._replay(op)
            families = self._sync_payments(db)
            if fid not in families:
                raise WorkflowError('FAMILY_NOT_FOUND')
            account = self._payment_account(db, fid, families[fid])
            if body.get('expected_token') != account['token']:
                raise WorkflowError('STALE_SETTLEMENT')
            if account['blockers']:
                raise WorkflowError(account['blockers'][0])
            aid = 'approval-' + fingerprint([user.actor_id, body['operation_key']])[:24]
            db.execute('INSERT INTO pay_entitlements VALUES(?,?,?,?,?,?,?,?)',
                       (aid, fid, account['active_run_id'], account['active_claim_id'], account['material'],
                        cents(account['proposed_entitlement']), user.actor_id, _now()))
            db.execute('INSERT INTO pay_approval_snapshots VALUES(?,?)', (aid, canonical({'account': account, 'claims': families[fid]})))
            issued = []
            for direction, amount in (('payment', account['new_payment']), ('recovery', account['new_recovery'])):
                if cents(amount):
                    iid = 'instruction-' + fingerprint([aid, direction])[:24]
                    kind = 'claim_back' if direction == 'recovery' else 'top_up' if cents(account['paid']) else 'original'
                    db.execute('INSERT INTO pay_instructions VALUES(?,?,?,?,?,?,?,?,?,?)',
                               (iid, fid, aid, direction, kind, cents(amount), 'Approved', None, None, _now()))
                    issued.append(iid)
            self._audit(db, account['active_run_id'], 'SETTLEMENT_APPROVE', user, {'approval_id': aid, 'family_id': fid, 'instruction_ids': issued})
            result = {'approval_id': aid, 'instruction_ids': issued}
            finish_operation(db, body['operation_key'], result)
            return result

    def record_accounting(self, user, body):
        require_role(user, 'finance')
        if body.get('confirmed') is not True:
            raise WorkflowError('CONSENT_REQUIRED')
        iid, kind = identifier(body.get('instruction_id')), body.get('event')
        allowed = set(MONEY_EVENTS) | {'IMPORTED', 'IN_PROGRESS', 'OUTCOME_UNKNOWN', 'CANCELLED', 'UNPAID_CONFIRMED', 'FAILED'}
        if kind not in allowed:
            raise WorkflowError('INVALID_ACCOUNTING_EVENT')
        reference = text(body.get('reference'), maximum=160).casefold()
        when = event_date(body.get('date'))
        note = text(body.get('note', ''), maximum=1000, empty=True)
        amount = cents(body.get('amount'), positive=True) if kind in MONEY_EVENTS else 0
        with self._tx() as db:
            op = reserve_operation(db, body.get('operation_key'), 'ACCOUNTING_CONFIRM', user.actor_id, {'instruction_id': iid}, body)
            if not op['new']:
                return self.harness._replay(op)
            self._sync_payments(db)
            instruction = db.execute('SELECT * FROM pay_instructions WHERE instruction_id=?', (iid,)).fetchone()
            if not instruction:
                raise WorkflowError('INSTRUCTION_NOT_FOUND')
            if body.get('expected_state') != instruction['state']:
                raise WorkflowError('STALE_SETTLEMENT')
            existing = db.execute('SELECT * FROM pay_events WHERE reference=?', (reference,)).fetchone()
            if existing:
                raise WorkflowError('EVIDENCE_REUSED')
            direction = 'payment' if kind.startswith('PAYMENT') else 'recovery'
            reversal = body.get('reverses') if kind.endswith('_REVERSAL') else None
            if kind in MONEY_EVENTS:
                if instruction['direction'] != direction:
                    raise WorkflowError('INVALID_ACCOUNTING_EVENT')
                if reversal:
                    original = db.execute('SELECT * FROM pay_events WHERE event_id=?', (reversal,)).fetchone()
                    reversed_amount = db.execute('SELECT COALESCE(SUM(amount),0) FROM pay_events WHERE reverses=?', (reversal,)).fetchone()[0]
                    if not original or original['instruction_id'] != iid or original['kind'] != kind.removesuffix('_REVERSAL') or amount + reversed_amount > original['amount']:
                        raise WorkflowError('INVALID_REVERSAL')
                elif kind.endswith('_REVERSAL'):
                    raise WorkflowError('INVALID_REVERSAL')
            else:
                transitions = {
                    'IMPORTED': (('Exported',), 'Imported'),
                    'IN_PROGRESS': (('Exported', 'Imported'), 'InProgress'),
                    'OUTCOME_UNKNOWN': (LIVE, 'Unknown'),
                    'CANCELLED': (LIVE, 'Cancelled'),
                    'UNPAID_CONFIRMED': (('LegacyUnconfirmed', 'Unknown', 'InProgress'), 'Imported'),
                    'FAILED': (LIVE, 'Cancelled'),
                }
                permitted, state = transitions[kind]
                if instruction['state'] not in permitted:
                    raise WorkflowError('INVALID_ACCOUNTING_TRANSITION')
                db.execute('UPDATE pay_instructions SET state=? WHERE instruction_id=?', (state, iid))
            eid = 'event-' + fingerprint([user.actor_id, body['operation_key']])[:24]
            db.execute('INSERT INTO pay_events VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                       (eid, iid, instruction['family_id'], kind, amount, reference, when, reversal, user.actor_id, note, _now()))
            if kind in ('PAYMENT', 'RECOVERY'):
                state = 'Completed' if self._remaining(db, instruction) == 0 else instruction['state'] if instruction['state'] in ('Cancelled', 'CancellationRequired') else 'Imported'
                db.execute('UPDATE pay_instructions SET state=? WHERE instruction_id=?', (state, iid))
            # Reversals close the old instruction; any new payout needs fresh consent.
            if kind.endswith('_REVERSAL'):
                db.execute("UPDATE pay_instructions SET state='Cancelled' WHERE instruction_id=?", (iid,))
            self._sync_payments(db)
            self._audit(db, 'payments', 'ACCOUNTING_CONFIRM', user, {'event_id': eid, 'instruction_id': iid, 'event': kind})
            result = {'event_id': eid}
            finish_operation(db, body['operation_key'], result)
            return result

    @staticmethod
    def _run_member_stale(db, item):
        instruction = db.execute('SELECT * FROM pay_instructions WHERE instruction_id=?', (item['instruction_id'],)).fetchone()
        return (not instruction or instruction['payment_run'] != item.get('payment_run')
                or instruction['state'] not in ('Reserved', 'Exported', 'Imported', 'InProgress')
                or db.execute("SELECT 1 FROM pay_events WHERE instruction_id=? AND kind IN ('PAYMENT','RECOVERY','PAYMENT_REVERSAL','RECOVERY_REVERSAL')", (item['instruction_id'],)).fetchone() is not None)

    def create_payment_run(self, user, body):
        require_role(user, 'finance')
        handoff = body.get('purpose') == 'accounting_handoff'
        prepared_at = datetime.now(ZoneInfo('Asia/Singapore'))
        # Handoff exports have preparation metadata, not an invented payment schedule.
        when = prepared_at.date().isoformat() if handoff else event_date(body.get('date'))
        cutoff = prepared_at.isoformat() if handoff else text(body.get('cutoff'), maximum=64)
        try:
            parsed = datetime.fromisoformat(cutoff)
            if parsed.tzinfo is None or parsed.astimezone(ZoneInfo('Asia/Singapore')).date() > date.fromisoformat(when):
                raise ValueError()
        except ValueError:
            raise WorkflowError('INVALID_DATE') from None
        slot, ids = (0 if handoff else body.get('slot')), body.get('instruction_ids')
        if type(slot) is not int or slot not in ((0,) if handoff else (1, 2)) or type(ids) is not list or not ids or len(ids) > 1000 or len(set(ids)) != len(ids):
            raise WorkflowError('INVALID_PAYMENT_RUN')
        for iid in ids:
            identifier(iid)
        with self._tx() as db:
            op = reserve_operation(db, body.get('operation_key'), 'PAYMENT_RUN', user.actor_id, {'instruction_ids': sorted(ids)}, body)
            if not op['new']:
                return self.harness._replay(op)
            self._sync_payments(db)
            rows = []
            for iid in ids:
                instruction = db.execute('SELECT i.*,a.amount AS entitlement,a.claim_id,a.actor AS approver FROM pay_instructions i JOIN pay_entitlements a ON a.approval_id=i.approval_id WHERE instruction_id=?', (iid,)).fetchone()
                if not instruction or instruction['state'] != 'Approved':
                    raise WorkflowError('INSTRUCTION_NOT_READY')
                if datetime.fromisoformat(instruction['created_at']) > parsed:
                    raise WorkflowError('AFTER_PAYMENT_CUTOFF')
                rows.append(dict(instruction))
            version = db.execute('SELECT count(*) FROM pay_runs WHERE substr(pay_date,1,7)=? AND slot=?', (when[:7], slot)).fetchone()[0] + 1
            rid = f'export-{when}-v{version}' if handoff else f'run-{when[:7]}-{slot}-v{version}'
            for item in rows:
                item['payment_run'] = rid
            snapshot = {'run_id': rid, 'date': when, 'cutoff': cutoff, 'slot': slot, 'version': version, 'instructions': rows}
            if handoff:
                snapshot = {'run_id': rid, 'purpose': 'accounting_handoff',
                            'prepared_at': cutoff, 'version': version, 'instructions': rows}
            digest = fingerprint(snapshot)
            headers = ['Instruction ID', 'Family ID', 'Claim ID', 'Type', 'Currency', 'Approved entitlement', 'Net paid at preparation', 'Amount this instruction', 'Approval reference', 'Export reference' if handoff else 'Payment run', 'Version', 'Transfer references', 'Transferred to date', 'Recovered to date', 'Outstanding instruction amount', 'Claim revision']
            books = {}
            for direction in ('payment', 'recovery'):
                content = []
                for item in rows:
                    if item['direction'] != direction:
                        continue
                    references = '; '.join(r['reference'] for r in db.execute("SELECT reference FROM pay_events WHERE family_id=? AND kind='PAYMENT'", (item['family_id'],)))
                    approval_snapshot = json.loads(db.execute('SELECT payload FROM pay_approval_snapshots WHERE approval_id=?', (item['approval_id'],)).fetchone()[0])
                    revision = next((str(c['revision']) for c in approval_snapshot.get('claims', []) if c['claim_id'] == item['claim_id']), 'Legacy snapshot')
                    paid = sum((1 if r['kind'] == 'PAYMENT' else -1) * r['amount'] for r in db.execute("SELECT kind,amount FROM pay_events WHERE family_id=? AND kind IN ('PAYMENT','PAYMENT_REVERSAL')", (item['family_id'],)))
                    recovered = paid - self._net(db, item['family_id'])
                    content.append([item['instruction_id'], item['family_id'], item['claim_id'], item['kind'], 'SGD',
                                    (money(item['entitlement']),), (money(self._net(db, item['family_id'])),), (money(item['amount']),),
                                    item['approval_id'], rid, str(version), references, (money(paid),), (money(recovered),), (money(item['amount']),), revision])
                books[direction] = workbook(headers, content, 'Approved payments' if direction == 'payment' else 'Claim back')
            db.execute('INSERT INTO pay_runs VALUES(?,?,?,?,?,?,?,?,?)',
                       (rid, when, cutoff, slot, digest, canonical(snapshot), books['payment'], books['recovery'], _now()))
            for iid in ids:
                db.execute("UPDATE pay_instructions SET state='Reserved',payment_run=? WHERE instruction_id=?", (rid, iid))
            self._audit(db, 'payments', 'PAYMENT_RUN', user, {'payment_run': rid, 'digest': digest, 'instruction_ids': ids})
            result = {'run_id': rid, 'digest': digest}
            finish_operation(db, body['operation_key'], result)
            return result

    def export_payment_run(self, user, body):
        require_role(user, 'finance')
        kind = body.get('kind')
        if kind not in ('payment', 'recovery'):
            raise WorkflowError('INVALID_REQUEST')
        with self._tx() as db:
            op = reserve_operation(db, body.get('operation_key'), 'PAYMENT_EXPORT', user.actor_id, {'run_id': body.get('run_id'), 'kind': kind}, body)
            self._sync_payments(db)
            run = db.execute('SELECT * FROM pay_runs WHERE run_id=?', (body.get('run_id'),)).fetchone()
            if not run or run['digest'] != body.get('digest'):
                raise WorkflowError('STALE_PAYMENT_RUN')
            items = [i for i in json.loads(run['snapshot'])['instructions'] if i['direction'] == kind]
            if not items or any(self._run_member_stale(db, item) for item in items):
                raise WorkflowError('STALE_PAYMENT_RUN')
            for item in items:
                db.execute("UPDATE pay_instructions SET state='Exported' WHERE instruction_id=? AND state='Reserved'", (item['instruction_id'],))
            content = bytes(run['payments' if kind == 'payment' else 'recoveries'])
            result = {'run_id': run['run_id'], 'kind': kind, 'file_digest': hashlib.sha256(content).hexdigest()}
            if op['new']:
                finish_operation(db, body['operation_key'], result)
                self._audit(db, 'payments', 'PAYMENT_EXPORT', user, result)
            else:
                self.harness._replay(op)
            return content

    def issue_payment_run(self, user, body):
        content = self.export_payment_run(user, body)
        return {'run_id': body['run_id'], 'kind': body['kind'], 'file_digest': hashlib.sha256(content).hexdigest()}

    def payment_run_file(self, user, run_id, kind, digest):
        require_role(user, 'finance')
        if kind not in ('payment', 'recovery'):
            raise WorkflowError('INVALID_REQUEST')
        with self._tx() as db:
            self._sync_payments(db)
            run = db.execute('SELECT * FROM pay_runs WHERE run_id=?', (run_id,)).fetchone()
            if not run or run['digest'] != digest:
                raise WorkflowError('STALE_PAYMENT_RUN')
            items = [i for i in json.loads(run['snapshot'])['instructions'] if i['direction'] == kind]
            if not items or any(self._run_member_stale(db, item) for item in items):
                raise WorkflowError('STALE_PAYMENT_RUN')
            if any(db.execute('SELECT state FROM pay_instructions WHERE instruction_id=?', (i['instruction_id'],)).fetchone()[0] == 'Reserved' for i in items):
                raise WorkflowError('PAYMENT_RUN_NOT_ISSUED')
            return bytes(run['payments' if kind == 'payment' else 'recoveries'])

    def payment_run_history(self, user, run_id, kind, digest):
        require_role(user, 'finance')
        if kind not in ('payment', 'recovery'):
            raise WorkflowError('INVALID_REQUEST')
        with self._tx() as db:
            run = db.execute('SELECT * FROM pay_runs WHERE run_id=?', (run_id,)).fetchone()
            if not run or run['digest'] != digest:
                raise WorkflowError('PAYMENT_RUN_NOT_FOUND')
            return bytes(run['payments' if kind == 'payment' else 'recoveries'])

    def payment_claim_status(self, db, claim):
        families = self._sync_payments(db)
        fid = self._family_id(claim)
        if fid not in families:
            return {}
        account = self._payment_account(db, fid, families[fid])
        pending_payment = cents(account['pending_payment'])
        pending_recovery = cents(account['pending_recovery'])
        new_adjustment = cents(account['new_payment']) or cents(account['new_recovery'])
        approved = account['approval_current'] and not account['blockers'] and not new_adjustment
        if claim['calculation'] and claim['calculation']['status'] == 'Superseded':
            status, approved = 'Superseded', True
        elif account['blockers']:
            status = 'Accounting confirmation needed' if 'ACCOUNTING_CONFIRMATION_REQUIRED' in account['blockers'] else 'Claim review required'
        elif not account['approval_current']:
            status = 'Correction awaiting approval' if account['approved_entitlement'] else 'Awaiting payment approval'
        elif pending_recovery:
            status = 'Recovery due'
        elif pending_payment:
            status = 'Part-paid' if cents(account['paid']) else 'Approved—awaiting payment'
        elif new_adjustment:
            status = 'Adjustment awaiting approval'
        else:
            status = 'Settled'
        return {'payment_status': status, 'payment_approved': bool(approved), 'payment_family_id': fid,
                'payment_review': {key: account[key] for key in
                    ('token', 'new_payment', 'new_recovery', 'net_paid', 'blockers')}}
