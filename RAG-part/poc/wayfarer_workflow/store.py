"""Transactional local demonstration state, explicit approval and safe XLSX export.

This is a labelled fictional workflow. An entered demo officer name is not
production authentication, and exporting a spreadsheet never executes payment.
"""
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import xml.etree.ElementTree as ET
from io import BytesIO
import zipfile


class WorkflowError(ValueError):
    """Finite, content-free errors safe to return to the local dashboard."""


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def fingerprint(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def _now():
    return datetime.now(timezone.utc).isoformat()


def _actor(actor):
    if not isinstance(actor, str) or not actor.strip() or len(actor) > 80 or any(ord(c) < 32 for c in actor):
        raise WorkflowError('ACTOR_REQUIRED')
    return actor.strip()


def _money(value):
    if not isinstance(value, str) or not re.fullmatch(r'(?:0|[1-9][0-9]{0,11})\.[0-9]{2}', value):
        raise WorkflowError('INVALID_AMOUNT')
    return Decimal(value)


def _xlsx(snapshot, approval):
    ns = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    root = ET.Element('worksheet', xmlns=ns)
    data = ET.SubElement(root, 'sheetData')
    rows = [['Claim ID', 'Tour Code', 'Claimed SGD', 'Calculated SGD', 'Approval ID',
             'Demo approver', 'Approval time UTC', 'Classification']]
    for claim in snapshot['batch']['claims']:
        rows.append([claim['claim_id'], claim['tour_code'], claim['claimed_amount'],
                     claim['calculated_amount'], approval['snapshot_id'], approval['actor'],
                     approval['approved_at'], 'Fictional demonstration — not Accounting import certified'])
    for number, values in enumerate(rows, 1):
        row = ET.SubElement(data, 'row', r=str(number))
        for column, value in enumerate(values):
            ref = f'{chr(65 + column)}{number}'
            if number > 1 and column in (2, 3):
                _money(value)
                cell = ET.SubElement(row, 'c', r=ref, t='n')
                ET.SubElement(cell, 'v').text = value
            else:
                cell = ET.SubElement(row, 'c', r=ref, t='inlineStr')
                ET.SubElement(ET.SubElement(cell, 'is'), 't').text = str(value)
    parts = {
        '[Content_Types].xml': '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
        '_rels/.rels': '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        'xl/workbook.xml': '<?xml version="1.0"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Approved demo claims" sheetId="1" r:id="rId1"/></sheets></workbook>',
        'xl/_rels/workbook.xml.rels': '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
        'xl/worksheets/sheet1.xml': ET.tostring(root, encoding='unicode', xml_declaration=True),
    }
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as workbook:
        for name, text in sorted(parts.items()):
            info = zipfile.ZipInfo(name, date_time=(2000, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            workbook.writestr(info, text.encode())
    return buffer.getvalue()


class WorkflowStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._transaction() as db:
            db.execute('CREATE TABLE IF NOT EXISTS runs (run_id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, version INTEGER NOT NULL, batch TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS approvals (snapshot_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, fingerprint TEXT NOT NULL, actor TEXT NOT NULL, approved_at TEXT NOT NULL, snapshot TEXT NOT NULL, UNIQUE(run_id,fingerprint))')
            db.execute('CREATE TABLE IF NOT EXISTS exports (snapshot_id TEXT PRIMARY KEY, path TEXT NOT NULL, digest TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS audit (sequence INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, at TEXT NOT NULL, action TEXT NOT NULL, actor TEXT NOT NULL, metadata TEXT NOT NULL)')

    @contextmanager
    def _transaction(self):
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _audit(db, run_id, action, actor, metadata):
        db.execute('INSERT INTO audit(run_id,at,action,actor,metadata) VALUES(?,?,?,?,?)',
                   (run_id, _now(), action, actor, canonical(metadata)))

    @staticmethod
    def _view(db, run_id, expected=None):
        row = db.execute('SELECT * FROM runs WHERE run_id=?', (run_id,)).fetchone()
        if row is None:
            raise WorkflowError('RUN_NOT_FOUND')
        if expected is not None and row['fingerprint'] != expected:
            raise WorkflowError('STALE_VERSION')
        approval = db.execute('SELECT snapshot_id,actor,approved_at FROM approvals WHERE run_id=? AND fingerprint=?',
                              (run_id, row['fingerprint'])).fetchone()
        return {'run_id': run_id, 'fingerprint': row['fingerprint'], 'version': row['version'],
                'batch': json.loads(row['batch']), 'approval': dict(approval) if approval else None,
                'identity_mode': 'local fictional demonstration; no production authentication'}

    def ingest(self, batch):
        batch = deepcopy(batch)
        if batch.get('classification') != 'fictional_benchmark' or batch.get('expected_labels_used') is not False:
            raise WorkflowError('FICTIONAL_ONLY')
        run_id = batch.get('run_id')
        claims = batch.get('claims')
        if (not isinstance(run_id, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}', run_id)
                or not isinstance(claims, list) or not claims or len(claims) > 1000
                or len({c.get('claim_id') for c in claims}) != len(claims)):
            raise WorkflowError('INVALID_BATCH')
        digest = fingerprint(batch)
        with self._transaction() as db:
            row = db.execute('SELECT fingerprint FROM runs WHERE run_id=?', (run_id,)).fetchone()
            if row:
                if row['fingerprint'] != digest:
                    raise WorkflowError('RUN_CONFLICT')
            else:
                db.execute('INSERT INTO runs VALUES(?,?,?,?)', (run_id, digest, 1, canonical(batch)))
                self._audit(db, run_id, 'IMPORT', 'batch processor', {'claim_count': len(claims), 'fingerprint': digest})
            return self._view(db, run_id)

    def list_runs(self):
        with self._transaction() as db:
            return [self._view(db, row['run_id']) for row in db.execute('SELECT run_id FROM runs ORDER BY rowid DESC').fetchall()]

    def get_run(self, run_id):
        with self._transaction() as db:
            return self._view(db, run_id)

    def approve(self, run_id, expected_fingerprint, actor):
        actor = _actor(actor)
        with self._transaction() as db:
            current = self._view(db, run_id, expected_fingerprint)
            if any(c.get('status') not in ('ReviewReady', 'Superseded') or c.get('calculated_amount') is None
                   or c.get('claimed_amount') is None for c in current['batch']['claims']):
                raise WorkflowError('CLAIMS_BLOCKED')
            for claim in current['batch']['claims']:
                _money(claim['calculated_amount'])
                _money(claim['claimed_amount'])
            if current['approval']:
                return current['approval']
            snapshot_id = 'approval-' + fingerprint([run_id, expected_fingerprint])[:24]
            at = _now()
            db.execute('INSERT INTO approvals VALUES(?,?,?,?,?,?)',
                       (snapshot_id, run_id, expected_fingerprint, actor, at, canonical(current)))
            self._audit(db, run_id, 'APPROVE', actor, {'snapshot_id': snapshot_id, 'fingerprint': expected_fingerprint})
            return {'snapshot_id': snapshot_id, 'actor': actor, 'approved_at': at}

    def correct(self, run_id, claim_id, patch, expected_fingerprint, actor, reason):
        actor = _actor(actor)
        allowed = {'days', 'hr_status', 'scheduled_departure', 'rooming_guests', 'claimed_amount',
                   'ops_status', 'ops_daily_rate', 'ops_total', 'replaces_claim_id'}
        if (not isinstance(patch, dict) or not patch or set(patch) - allowed
                or not isinstance(reason, str) or not reason.strip() or len(reason) > 200):
            raise WorkflowError('INVALID_CORRECTION')
        with self._transaction() as db:
            current = self._view(db, run_id, expected_fingerprint)
            batch = current['batch']
            claim = next((c for c in batch['inputs'] if c['claim_id'] == claim_id), None)
            if claim is None:
                raise WorkflowError('CLAIM_NOT_FOUND')
            claim.update(deepcopy(patch))
            resolved = {
                'rooming_guests': {'MISSING_ROOMING_TOTAL', 'CONFLICTING_ROOMING_TOTALS', 'INVALID_ROOMING_GUESTS', 'AI_MISSING_ROOMING_GUESTS'},
                'scheduled_departure': {'MISSING_SCHEDULED_DEPARTURE', 'INVALID_SCHEDULED_DEPARTURE', 'AI_MISSING_SCHEDULED_DEPARTURE'},
                'days': {'MISSING_TOUR_DAYS', 'INVALID_DAYS'},
                'hr_status': {'MISSING_HR_STATUS', 'INVALID_HR_STATUS'},
                'claimed_amount': {'MISSING_CLAIMED_AMOUNT', 'INVALID_CLAIMED_AMOUNT', 'AI_MISSING_CLAIMED_AMOUNT'},
            }
            cleared = set().union(*(resolved.get(field, set()) for field in patch))
            claim['issues'] = [code for code in claim.get('issues', []) if code not in cleared]
            claim['input_fingerprint'] = fingerprint({k: v for k, v in claim.items() if k != 'input_fingerprint'})
            from .rules import calculate_batch
            batch['claims'] = calculate_batch(batch['inputs'], batch['policy'])
            batch.setdefault('manual_corrections', []).append({'claim_id': claim_id, 'fields': sorted(patch),
                                                              'actor': actor, 'reason_code': 'OFFICER_CORRECTION'})
            digest = fingerprint(batch)
            db.execute('UPDATE runs SET fingerprint=?,version=?,batch=? WHERE run_id=?',
                       (digest, current['version'] + 1, canonical(batch), run_id))
            self._audit(db, run_id, 'CORRECT', actor, {'claim_id': claim_id, 'fields': sorted(patch), 'fingerprint': digest})
            return self._view(db, run_id)

    def export(self, run_id, expected_fingerprint, output_dir):
        with self._transaction() as db:
            current = self._view(db, run_id, expected_fingerprint)
            approval = current['approval']
            if approval is None:
                raise WorkflowError('APPROVAL_REQUIRED')
            prior = db.execute('SELECT path,digest FROM exports WHERE snapshot_id=?', (approval['snapshot_id'],)).fetchone()
            if prior:
                path = Path(prior['path'])
                if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != prior['digest']:
                    raise WorkflowError('EXPORT_INTEGRITY')
                return path
            output_dir = Path(output_dir).resolve()
            output_dir.mkdir(parents=True, exist_ok=True)
            path = output_dir / (approval['snapshot_id'] + '.xlsx')
            data = _xlsx(current, approval)
            if path.exists() and path.read_bytes() != data:
                raise WorkflowError('EXPORT_INTEGRITY')
            temporary = path.with_suffix('.xlsx.tmp')
            temporary.write_bytes(data)
            temporary.replace(path)
            digest = hashlib.sha256(data).hexdigest()
            db.execute('INSERT INTO exports VALUES(?,?,?)', (approval['snapshot_id'], str(path), digest))
            self._audit(db, run_id, 'EXPORT', 'application export', {'snapshot_id': approval['snapshot_id'], 'digest': digest})
            return path

    def history(self, run_id):
        with self._transaction() as db:
            return [{**dict(row), 'metadata': json.loads(row['metadata'])}
                    for row in db.execute('SELECT * FROM audit WHERE run_id=? ORDER BY sequence', (run_id,)).fetchall()]
