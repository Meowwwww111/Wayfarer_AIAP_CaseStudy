"""Deterministic synthetic XLSX exports with independent structural validation.

This template is a local demonstration contract, not an Accounting mapping.
Only exact approved member rows and separate currency totals are exported.
"""
from datetime import datetime
from decimal import Decimal, localcontext
import hashlib
from io import BytesIO
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

from .store import WorkflowError, canonical


_VERSION = 'wayfarer-synthetic-xlsx-v1'
_COLUMNS = ('Claim ID', 'Tour Code', 'Revision', 'Currency', 'Claimed Amount', 'Calculated Amount')
SYNTHETIC_TEMPLATE = {'version': _VERSION, 'columns': list(_COLUMNS), 'currency': 'SGD'}
_MONEY = re.compile(r'(?:0|[1-9][0-9]{0,11})\.[0-9]{2}\Z')
_DIGEST = re.compile(r'[a-f0-9]{64}\Z')
_NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
_TAG = '{' + _NS + '}'
_CLASSIFICATION = 'Fictional demonstration; no Accounting import or payment execution'
_SHEETS = ('Claims', 'Totals', 'Control')


def _template(template):
    if template != {'version': _VERSION, 'columns': list(_COLUMNS), 'currency': 'SGD'}:
        raise WorkflowError('TEMPLATE_UNSUPPORTED')


def _text(value):
    if not isinstance(value, str) or not value or len(value) > 512:
        raise WorkflowError('EXPORT_TEXT')
    if value[0].isspace() or value[0] in '=+-@' or any(unicodedata.category(c).startswith('C') for c in value):
        raise WorkflowError('FORMULA_TEXT')
    return value


def _money(value):
    if not isinstance(value, str) or not _MONEY.fullmatch(value):
        raise WorkflowError('EXPORT_AMOUNT')
    return Decimal(value)


def _inputs(snapshot, approval, template):
    _template(template)
    if not isinstance(snapshot, dict) or not isinstance(approval, dict):
        raise WorkflowError('EXPORT_SNAPSHOT')
    for key in ('batch_id', 'run_id'):
        _text(snapshot.get(key))
    digest = snapshot.get('digest')
    if not isinstance(digest, str) or not _DIGEST.fullmatch(digest):
        raise WorkflowError('EXPORT_SNAPSHOT')
    if approval.get('snapshot_digest') != digest:
        raise WorkflowError('APPROVAL_STALE')
    if snapshot.get('template_version', _VERSION) != _VERSION:
        raise WorkflowError('TEMPLATE_UNSUPPORTED')
    for key in ('actor_id', 'display_name', 'approved_at'):
        _text(approval.get(key))
    try:
        approved_at = datetime.fromisoformat(approval['approved_at'])
        if approved_at.tzinfo is None:
            raise ValueError()
    except ValueError:
        raise WorkflowError('EXPORT_APPROVAL') from None
    members = snapshot.get('members')
    totals = snapshot.get('totals')
    if (not isinstance(members, list) or not 0 < len(members) <= 1000
            or not isinstance(totals, dict) or set(totals) != {'SGD'}):
        raise WorkflowError('EXPORT_MEMBERS')
    seen = set()
    with localcontext() as context:
        context.prec = 50
        calculated_total = Decimal('0.00')
        for member in members:
            if not isinstance(member, dict):
                raise WorkflowError('EXPORT_MEMBERS')
            identifier = _text(member.get('claim_id'))
            _text(member.get('tour_code'))
            if identifier in seen:
                raise WorkflowError('EXPORT_MEMBERS')
            seen.add(identifier)
            if type(member.get('revision')) is not int or member['revision'] <= 0:
                raise WorkflowError('EXPORT_REVISION')
            if member.get('currency') != 'SGD':
                raise WorkflowError('EXPORT_CURRENCY')
            _money(member.get('claimed_amount'))
            calculated_total += _money(member.get('calculated_amount'))
        if _money(totals['SGD']) != calculated_total:
            raise WorkflowError('EXPORT_TOTALS')
    if not isinstance(snapshot.get('context'), dict):
        raise WorkflowError('EXPORT_CONTEXT')
    try:
        context_digest = hashlib.sha256(canonical(snapshot['context']).encode()).hexdigest()
    except (TypeError, ValueError, RecursionError):
        raise WorkflowError('EXPORT_CONTEXT') from None
    return context_digest


def _control_rows(snapshot, approval, context_digest):
    return [
        ('Batch ID', snapshot['batch_id']), ('Run ID', snapshot['run_id']),
        ('Snapshot Digest', snapshot['digest']), ('Template Version', _VERSION),
        ('Approver ID', approval['actor_id']), ('Demo approver', approval['display_name']),
        ('Approval time UTC', approval['approved_at']), ('Classification', _CLASSIFICATION),
        ('Context Digest', context_digest),
    ]


def _column(number):
    value = ''
    while number:
        number, remainder = divmod(number - 1, 26)
        value = chr(65 + remainder) + value
    return value


def _sheet(rows):
    root = ET.Element('worksheet', xmlns=_NS)
    data = ET.SubElement(root, 'sheetData')
    for number, values in enumerate(rows, 1):
        row = ET.SubElement(data, 'row', r=str(number))
        for index, (kind, value) in enumerate(values, 1):
            cell = ET.SubElement(row, 'c', r=_column(index) + str(number), t=kind)
            if kind == 'n':
                ET.SubElement(cell, 'v').text = str(value)
            else:
                ET.SubElement(ET.SubElement(cell, 'is'), 't').text = _text(value)
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


def _package_parts(sheet_names=_SHEETS):
    content_ns = 'http://schemas.openxmlformats.org/package/2006/content-types'
    rels_ns = 'http://schemas.openxmlformats.org/package/2006/relationships'
    doc_rels = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    content = ET.Element('Types', xmlns=content_ns)
    for extension, kind in [('rels', 'application/vnd.openxmlformats-package.relationships+xml'), ('xml', 'application/xml')]:
        ET.SubElement(content, 'Default', Extension=extension, ContentType=kind)
    ET.SubElement(content, 'Override', PartName='/xl/workbook.xml',
                  ContentType='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml')
    for number in range(1, 4):
        ET.SubElement(content, 'Override', PartName=f'/xl/worksheets/sheet{number}.xml',
                      ContentType='application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml')
    rels = ET.Element('Relationships', xmlns=rels_ns)
    ET.SubElement(rels, 'Relationship', Id='rId1', Type=doc_rels + '/officeDocument', Target='xl/workbook.xml')
    workbook = ET.Element('workbook', xmlns=_NS, **{'xmlns:r': doc_rels})
    sheets = ET.SubElement(workbook, 'sheets')
    workbook_rels = ET.Element('Relationships', xmlns=rels_ns)
    for number, name in enumerate(sheet_names, 1):
        ET.SubElement(sheets, 'sheet', name=name, sheetId=str(number), **{'r:id': f'rId{number}'})
        ET.SubElement(workbook_rels, 'Relationship', Id=f'rId{number}', Type=doc_rels + '/worksheet',
                      Target=f'worksheets/sheet{number}.xml')
    return {name: ET.tostring(root, encoding='utf-8', xml_declaration=True) for name, root in [
        ('[Content_Types].xml', content), ('_rels/.rels', rels),
        ('xl/workbook.xml', workbook), ('xl/_rels/workbook.xml.rels', workbook_rels),
    ]}


def build_workbook(snapshot, approval, template):
    context_digest = _inputs(snapshot, approval, template)
    claims = [[('inlineStr', header) for header in _COLUMNS]]
    for member in snapshot['members']:
        claims.append([('inlineStr', member['claim_id']), ('inlineStr', member['tour_code']),
                       ('n', member['revision']), ('inlineStr', member['currency']),
                       ('n', member['claimed_amount']), ('n', member['calculated_amount'])])
    totals = [[('inlineStr', 'Currency'), ('inlineStr', 'Total')],
              [('inlineStr', 'SGD'), ('n', snapshot['totals']['SGD'])]]
    controls = [[('inlineStr', key), ('inlineStr', value)]
                for key, value in _control_rows(snapshot, approval, context_digest)]
    parts = _package_parts()
    for number, rows in enumerate((claims, totals, controls), 1):
        parts[f'xl/worksheets/sheet{number}.xml'] = _sheet(rows)
    output = BytesIO()
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as workbook:
        for name, data in sorted(parts.items()):
            entry = zipfile.ZipInfo(name, date_time=(2000, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            workbook.writestr(entry, data)
    return output.getvalue()


def _read_sheet(data):
    if b'<!DOCTYPE' in data.upper() or b'<!ENTITY' in data.upper():
        raise WorkflowError('WORKBOOK_INVALID')
    root = ET.fromstring(data)
    if root.tag != _TAG + 'worksheet' or len(root) != 1 or root[0].tag != _TAG + 'sheetData':
        raise WorkflowError('WORKBOOK_INVALID')
    result = []
    for number, row in enumerate(root[0], 1):
        if row.tag != _TAG + 'row' or row.attrib != {'r': str(number)}:
            raise WorkflowError('WORKBOOK_MISMATCH')
        values = []
        for index, cell in enumerate(row, 1):
            kind = cell.get('t')
            if (cell.tag != _TAG + 'c' or kind not in {'inlineStr', 'n'}
                    or cell.attrib != {'r': _column(index) + str(number), 't': kind} or len(cell) != 1):
                raise WorkflowError('WORKBOOK_MISMATCH')
            element = cell[0]
            if kind == 'n':
                if element.tag != _TAG + 'v' or len(element) or element.attrib:
                    raise WorkflowError('WORKBOOK_INVALID')
                value = element.text
                if not isinstance(value, str) or not re.fullmatch(r'[0-9]+(?:\.[0-9]{2})?', value):
                    raise WorkflowError('WORKBOOK_INVALID')
            else:
                if (element.tag != _TAG + 'is' or element.attrib or len(element) != 1
                        or element[0].tag != _TAG + 't' or element[0].attrib or len(element[0])):
                    raise WorkflowError('WORKBOOK_INVALID')
                value = _text(element[0].text)
            values.append((kind, value))
        result.append(values)
    return result


def validate_workbook(data, snapshot, approval, template):
    """Parse every exported cell, independently checking the frozen contract."""
    context_digest = _inputs(snapshot, approval, template)
    if not isinstance(data, bytes) or not 0 < len(data) <= 4_000_000:
        raise WorkflowError('WORKBOOK_INVALID')
    fixed_parts = _package_parts()
    expected_names = set(fixed_parts) | {f'xl/worksheets/sheet{number}.xml' for number in range(1, 4)}
    try:
        with zipfile.ZipFile(BytesIO(data)) as workbook:
            entries = workbook.infolist()
            if (len(entries) != len(expected_names) or {entry.filename for entry in entries} != expected_names
                    or sum(entry.file_size for entry in entries) > 8_000_000
                    or any(entry.flag_bits & 1 for entry in entries)):
                raise WorkflowError('WORKBOOK_INVALID')
            # Fixed OPC declarations have no editable or external relationships.
            if any(workbook.read(name) != value for name, value in fixed_parts.items()):
                raise WorkflowError('WORKBOOK_INVALID')
            claims, totals, controls = [_read_sheet(workbook.read(f'xl/worksheets/sheet{number}.xml'))
                                        for number in range(1, 4)]
    except (zipfile.BadZipFile, ET.ParseError, KeyError, OSError, RuntimeError, ValueError) as error:
        if isinstance(error, WorkflowError):
            raise
        raise WorkflowError('WORKBOOK_INVALID') from None
    expected_headers = [('inlineStr', value) for value in _COLUMNS]
    if not claims or claims[0] != expected_headers or len(claims) != len(snapshot['members']) + 1:
        raise WorkflowError('WORKBOOK_MISMATCH')
    for row, member in zip(claims[1:], snapshot['members']):
        if (len(row) != 6 or [kind for kind, _ in row] != ['inlineStr', 'inlineStr', 'n', 'inlineStr', 'n', 'n']
                or [value for _, value in row] != [member['claim_id'], member['tour_code'], str(member['revision']),
                                                  member['currency'], member['claimed_amount'], member['calculated_amount']]):
            raise WorkflowError('WORKBOOK_MISMATCH')
    if totals != [[('inlineStr', 'Currency'), ('inlineStr', 'Total')],
                  [('inlineStr', 'SGD'), ('n', snapshot['totals']['SGD'])]]:
        raise WorkflowError('WORKBOOK_MISMATCH')
    expected_control = [[('inlineStr', key), ('inlineStr', value)]
                        for key, value in _control_rows(snapshot, approval, context_digest)]
    if controls != expected_control:
        raise WorkflowError('WORKBOOK_MISMATCH')
    return {'template_version': _VERSION, 'file_digest': hashlib.sha256(data).hexdigest(),
            'row_count': len(snapshot['members']), 'member_ids': [member['claim_id'] for member in snapshot['members']],
            'totals': dict(snapshot['totals']), 'snapshot_digest': snapshot['digest']}
