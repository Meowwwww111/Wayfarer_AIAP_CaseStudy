"""Bounded, label-free reader for the fictional Wayfarer demonstration pack.

Only manifest headers are extracted. Passenger tables, hotel guest names and
boarding-pass ticket fields are never included in the returned projections.
Checked answers are deliberately outside this module's read boundary.
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager, redirect_stderr, redirect_stdout
import csv
from decimal import Decimal, InvalidOperation
import hashlib
from io import BytesIO, StringIO
import json
import logging
import os
from pathlib import Path, PurePosixPath
import re
from threading import RLock
import warnings
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from pypdf import PdfReader
from pypdf.errors import PdfReadError

DEFAULT_PACK = Path(__file__).resolve().parents[2] / 'AI-Processing-part/wayfarer-person-1-ai-bundle-2026-11-17-v4.zip'
MAX_MEMBERS = 2000
MAX_TOTAL_BYTES = 150_000_000
MAX_FILE_BYTES = 20_000_000
TOUR = re.compile(r'\b(?:AS|AU|EU)-[A-Z]{3}-\d{4}-[A-Z]\b')
MONEY = r'(?:S\$|\$)?\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)'
PASSPORT = re.compile(r'\b[XZ]\d{7}[A-Z]\b', re.I)
EMAIL = re.compile(r'[\w.+-]+@[\w.-]+')
_PARSER_OUTPUT_LOCK = RLock()


def _invalid():
    return ValueError('INVALID_PACK')


def _safe_name(name):
    if (not name or '\\' in name or '\x00' in name or ':' in name
            or name.startswith('/') or any(p in ('', '.', '..') for p in name.rstrip('/').split('/'))):
        raise _invalid()
    return PurePosixPath(name).as_posix()


def _zip_index(archive):
    members = archive.infolist()
    if len(members) > MAX_MEMBERS or sum(m.file_size for m in members) > MAX_TOTAL_BYTES:
        raise _invalid()
    result = {}
    seen = set()
    for member in members:
        name = _safe_name(member.filename)
        if name in seen or member.flag_bits & 1 or (member.external_attr >> 16) & 0o170000 == 0o120000:
            raise _invalid()
        seen.add(name)
        if not member.is_dir(): result[name] = member
    return result


class _Source:
    def __init__(self, entries, read):
        candidates = [n for n in entries if n.endswith('tour_assignments.csv') and PurePosixPath(n).name == 'tour_assignments.csv']
        if len(candidates) != 1: raise _invalid()
        prefix = candidates[0][:-len('tour_assignments.csv')]
        self.entries = {n[len(prefix):]: value for n, value in entries.items() if n.startswith(prefix)}
        self._read = read
        self.digests = {}

    def read(self, name):
        if PurePosixPath(name).name == 'checked_claims.csv': raise _invalid()
        entry = self.entries.get(name)
        if entry is None: raise _invalid()
        size = entry.stat().st_size if isinstance(entry, Path) else entry.file_size
        if size > MAX_FILE_BYTES: raise _invalid()
        data = self._read(entry)
        if len(data) != size: raise _invalid()
        self.digests[name] = hashlib.sha256(data).hexdigest()
        return data


def _source(path, stack):
    path = Path(path)
    if path.is_dir():
        entries = {}
        total = 0
        for entry in path.rglob('*'):
            if entry.is_symlink(): raise _invalid()
            if entry.is_file():
                entries[_safe_name(entry.relative_to(path).as_posix())] = entry
                total += entry.stat().st_size
                if len(entries) > MAX_MEMBERS or total > MAX_TOTAL_BYTES: raise _invalid()
        return _Source(entries, lambda p: p.read_bytes())
    if path.stat().st_size > MAX_TOTAL_BYTES: raise _invalid()
    archive = stack.enter_context(ZipFile(path))
    entries = _zip_index(archive)
    nested = [n for n in entries if re.search(r'(?:^|/)Sources/data-pack[^/]*\.zip$', n)]
    if nested:
        if len(nested) != 1 or entries[nested[0]].file_size > MAX_TOTAL_BYTES: raise _invalid()
        archive = stack.enter_context(ZipFile(BytesIO(archive.read(entries[nested[0]]))))
        entries = _zip_index(archive)
    return _Source(entries, archive.read)


def _amount(value):
    try:
        result = Decimal(str(value).replace(',', '').replace('S$', '').replace('$', '').strip())
        if not result.is_finite() or result < 0 or result > 1_000_000 or result.as_tuple().exponent < -2:
            raise _invalid()
        return format(result, '.2f')
    except (InvalidOperation, TypeError, ValueError):
        raise _invalid() from None


def _csv(source, name, key):
    text = source.read(name).decode('utf-8-sig')
    reader = csv.DictReader(StringIO(text))
    if not reader.fieldnames or key not in reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise _invalid()
    rows = {}
    for row in reader:
        value = row.get(key)
        if not value or value in rows or None in row or any(v is None for v in row.values()): raise _invalid()
        rows[value] = row
    return rows


def _policy(source):
    text = source.read('allowance_policy.md').decode('utf-8')
    version = re.search(r'Policy\s+([A-Z]+-\d+).*?Version\s+(\d+)', text, re.I)
    if not version: raise _invalid()
    with ZipFile(BytesIO(source.read('master_rate_sheet.xlsx'))) as book:
        index = _zip_index(book)
        namespace = {'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
        strings = []
        if 'xl/sharedStrings.xml' in index:
            root = ET.fromstring(book.read(index['xl/sharedStrings.xml']))
            strings = [''.join(s.itertext()) for s in root.findall('s:si', namespace)]
        root = ET.fromstring(book.read(index['xl/worksheets/sheet1.xml']))
        cells = {}
        for cell in root.findall('.//s:sheetData/s:row/s:c', namespace):
            value = cell.find('s:v', namespace)
            text_value = value.text if value is not None else ''
            if cell.get('t') == 's': text_value = strings[int(text_value)]
            elif cell.get('t') == 'inlineStr': text_value = ''.join(cell.find('s:is', namespace).itertext())
            if cell.get('r') in cells or cell.find('s:f', namespace) is not None: raise _invalid()
            cells[cell.get('r')] = text_value
        regions = {'Asia': 'AS', 'Australia': 'AU', 'Europe': 'EU'}
        rates = {}
        for row in (6, 7, 8):
            region = regions.get(cells.get(f'A{row}'))
            if region is None or region in rates: raise _invalid()
            rates[region] = {'staff': _amount(cells[f'B{row}']), 'freelancer': _amount(cells[f'C{row}'])}
        return {'version': f'{version[1].upper()}-v{version[2]}', 'daily_rates': rates,
                'midnight_amount': _amount(cells['C12']), 'large_group_amount': _amount(cells['C13'])}


class _StopHeader(Exception):
    pass


def _table_heading(text):
    return bool(re.search(r'passport|\bDOB\b|D\.O\.B|birth date|\bDOC NO\b|given name|full name|\bgender\b', text, re.I)
                or text.strip().casefold() in {'no', 'no.', 'seq', 's/n', '#', 'surname', 'name', 'sex'})


def _kind(name):
    name = PurePosixPath(name).name.casefold()
    if 'boarding' in name or re.search(r'(?:^|[ _-])bps?(?:[ _.-]|$)', name): return 'boarding'
    if 'manifest' in name or 'passenger list' in name or name.startswith('pnl_'): return 'manifest'
    if any(s in name for s in ('rooming', 'guest list', 'gruppenliste', 'zimmerliste', 'chambres', 'grm_', 'grp_rooming', 'rl_')) or re.search(r'\brl\b', name): return 'rooming'
    if 'claim' in name or 'allowance' in name: return 'claim'
    return 'unknown'


def _time(text):
    compact = re.sub(r'\s+', '', text).upper().replace('.', ':')
    match = re.fullmatch(r'(\d{1,2}):(\d{2})(AM|PM)?', compact)
    if not match and re.fullmatch(r'\d{4}', compact):
        compact = compact[:2] + ':' + compact[2:]; match = re.fullmatch(r'(\d{2}):(\d{2})', compact)
    if not match: return None
    hour, minute = int(match[1]), int(match[2])
    ampm = match[3] if match.lastindex == 3 else None
    if minute > 59 or (ampm and not 1 <= hour <= 12) or (not ampm and hour > 23): return None
    if ampm: hour = hour % 12 + (12 if ampm == 'PM' else 0)
    return f'{hour:02}:{minute:02}'


def _schedule(header):
    clock = r'(\d{1,2}[:.]\d{2}\s*(?:[ap]m)?|\d{4})(?!\d)'
    patterns = [r'Scheduled departure\s*:?\s*(?:\d{1,2}\s+[A-Z]{3}\s+\d{4}\s+)?' + clock,
                r'\b(?:STD|ETD)\s*:?\s*' + clock,
                r'Departs[^\n]*?\bat\s*' + clock + r'\s*\(scheduled\)']
    candidates = []
    for pattern in patterns:
        for match in re.finditer(pattern, header, re.I):
            value = _time(match[1])
            if value: candidates.append((value, match[0].strip()))
    values = {value for value, _ in candidates}
    if len(values) > 1:
        return None, '\n'.join(dict.fromkeys(quote for _, quote in candidates)), True
    if candidates: return candidates[0][0], candidates[0][1], False
    return None, None, False


def _outbound(header):
    route = re.search(r'\b([A-Z]{3})\s*[-–]\s*([A-Z]{3})\b', header)
    if route: return route[1] == 'SIN' and route[2] != 'SIN'
    return bool(re.search(r'\bSingapore(?:\s+Changi)?\s*\(SIN\)\s*(?:to|[-–])', header, re.I)
                or re.search(r'\bFrom\s*\n[^\n]*\bSIN\b', header, re.I))


def _hotel_total(text):
    # Extract only the count phrase, never the rest of a hotel letter/guest row.
    patterns = [r'\b(\d+)\s+(?:guests|pax)\b', r'\b(?:guests(?:\s+in\s+house)?|pax)\s*:?\s*(\d+)\b']
    for pattern in patterns:
        match = re.search(pattern, text, re.I)
        if match and int(match[1]) <= 1000: return int(match[1]), match[0]
    return None, None


@contextmanager
def _quiet_parser():
    """Discard third-party diagnostics; restore the host's state on every exit.

    Font parsing can log document strings before a text visitor is invoked.
    Do not buffer those strings or let them reach application diagnostics.
    """
    with _PARSER_OUTPUT_LOCK:
        previous_disable = logging.root.manager.disable
        with open(os.devnull, 'w') as sink, warnings.catch_warnings(), redirect_stdout(sink), redirect_stderr(sink):
            try:
                logging.disable(logging.CRITICAL)
                warnings.simplefilter('ignore')
                yield
            finally:
                logging.disable(previous_disable)


def _pdf(data, document):
    with _quiet_parser():
        try:
            return _parse_pdf(data, document)
        except Exception:
            # Parser exceptions may contain font/object bytes. Expose only a code.
            raise _invalid() from None


def _parse_pdf(data, document):
    kind = _kind(document)
    if not data.startswith(b'%PDF-'): raise _invalid()
    reader = PdfReader(BytesIO(data), strict=True)
    if reader.is_encrypted or not 1 <= len(reader.pages) <= 3: raise _invalid()
    # Only page one is needed: continuation manifest pages contain passengers.
    page = reader.pages[0]
    contents = page.get_contents()
    if contents is not None and len(contents.get_data()) > 5_000_000: raise _invalid()
    chunks, totals, codes = [], [], set()
    stopped = False
    safe_boundary = False
    text_size = 0

    def visit(text, *_):
        nonlocal stopped, safe_boundary, text_size, kind
        text = text.strip()
        if not text: return
        text_size += len(text)
        if text_size > 100_000: raise _invalid()
        if kind == 'unknown':
            if re.search(r'manifest|passenger name list|group passenger list', text, re.I): kind = 'manifest'
            elif re.search(r'boarding pass', text, re.I): kind = 'boarding'
            elif re.search(r'rooming|guest list|gruppenliste|zimmerliste', text, re.I): kind = 'rooming'
            elif re.search(r'claim|^MEMO$', text, re.I): kind = 'claim'
        private_heading = re.search(r'passport|\bDOB\b|D\.O\.B|birth date|\bDOC NO\b', text, re.I)
        if PASSPORT.search(text) or private_heading or (kind in ('manifest', 'unknown') and _table_heading(text)):
            stopped = True
            safe_boundary = bool(_table_heading(text)) and not PASSPORT.search(text)
            raise _StopHeader
        codes.update(TOUR.findall(text))
        if kind == 'manifest':
            chunks.append(text)
        elif kind == 'rooming':
            value, quote = _hotel_total(text)
            if value is not None: totals.append((value, quote))
        elif kind == 'claim':
            # Claims may be emails; neither addresses nor ticket identifiers help.
            safe = EMAIL.sub('[email omitted]', text)
            safe = re.sub(r'\b(?:ETKT|E-ticket)[^\n]*', '[ticket omitted]', safe, flags=re.I)
            chunks.append(safe)
        elif kind == 'boarding':
            # Presence is useful; ticket/name/PNR/boarding fields are unnecessary.
            raise _StopHeader

    try: page.extract_text(visitor_text=visit)
    except _StopHeader: pass
    result = {'document': document, 'page': 1, 'kind': kind, 'codes': codes, 'issues': []}
    if kind == 'manifest':
        header = '\n'.join(chunks)
        schedule, quote, conflict = _schedule(header) if safe_boundary else (None, None, False)
        if not safe_boundary: result['issues'].append('UNSAFE_MANIFEST_HEADER')
        elif not _outbound(header):
            result['issues'].append('UNVERIFIED_OUTBOUND_MANIFEST'); schedule, quote = None, None
        elif conflict: result['issues'].append('CONFLICTING_SCHEDULED_DEPARTURE')
        elif not schedule: result['issues'].append('MISSING_SCHEDULED_DEPARTURE')
        else: result.update(scheduled_departure=schedule, schedule_quote=quote)
        result['text'] = '\n'.join(sorted(codes)) + ('\n' + quote if quote else '')
    elif kind == 'rooming':
        values = {value for value, _ in totals}
        if len(values) == 1:
            result.update(rooming_guests=next(iter(values)), total_quote=totals[0][1])
        elif len(values) > 1: result['issues'].append('CONFLICTING_ROOMING_TOTALS')
        else: result['issues'].append('MISSING_ROOMING_TOTAL')
        result['text'] = '\n'.join(sorted(codes)) + '\n' + '\n'.join(dict.fromkeys(quote for _, quote in totals))
    elif kind == 'claim':
        if stopped: result['issues'].append('UNSAFE_CLAIM_CONTENT'); chunks = []
        result['text'] = '\n'.join(chunks)
    else:
        result['text'] = 'Boarding-pass document present.' if kind == 'boarding' else ''
        if kind == 'unknown': result['issues'].append('UNKNOWN_DOCUMENT_TYPE')
    return result


def _citation(field, document, quote, page=1):
    return {'field': field, 'document': document, 'page': page, 'quote': quote.strip()}


def _claim_amount(text):
    # A total may be inline, on the next line, or after an Ops note.
    # Preserve offsets while excluding historical values inside amendment notes.
    current = re.sub(r'\[amended by Ops,\s*was\s+[^\]]+\]',
                     lambda match: re.sub(r'[^\n]', ' ', match[0]), text, flags=re.I)
    patterns = [r'\b(?:total(?:\s+(?:claimed|claim))?|amount claimed)\s*[:=.\s]*' + MONEY,
                r'(?m)^Claim:\s*' + MONEY + r'\s*$']
    candidates = []
    for pattern in patterns:
        for match in re.finditer(pattern, current, re.I):
            if TOUR.search(match[0]): continue
            candidates.append((_amount(match[1]), text[match.start():match.end()]))
    values = {value for value, _ in candidates}
    if len(values) > 1:
        return None, [quote for _, quote in candidates], True
    if candidates: return candidates[0][0], [candidates[0][1]], False
    # Missing totals are itemized: sum line-item amounts, not daily rates.
    items = []
    for line in text.splitlines():
        if not re.search(r'allowance|midnight|large group', line, re.I) or re.search(r'not claimed|n/a|not applicable|no .*allowance', line, re.I): continue
        match = re.search(r'=\s*' + MONEY, line)
        if not match: match = re.search(r':\s*' + MONEY + r'\s*$', line)
        if match: items.append((_amount(match[1]), line))
    if items: return format(sum(Decimal(v) for v, _ in items), '.2f'), [q for _, q in items], False
    # Prose letter: the only payable sum is explicitly described as the amount.
    match = re.search(r'(?:comes to|which is)\s*' + MONEY, text, re.I)
    return (_amount(match[1]), [match[0]], False) if match else (None, [], False)


def _ops(text):
    result, citations = {'ops_status': None, 'ops_daily_rate': None, 'ops_total': None}, []
    for match in re.finditer(r'\[amended by Ops,\s*was\s+[^\]]+\]', text, re.I):
        before = text[:match.start()]
        after = text[match.end():]
        note = match[0]
        status = re.search(r'\b(staff|freelancer|freelance)\s*$', before, re.I)
        if status:
            field, value = 'ops_status', 'staff' if status[1].casefold() == 'staff' else 'freelancer'
            quote = status[0] + note
        elif (total_label := re.search(r'\btotal\s*$', before, re.I)):
            amount = re.match(r'\s*' + MONEY, after)
            if not amount: continue
            field, value = 'ops_total', _amount(amount[1])
            quote = text[total_label.start():match.end() + amount.end()]
        else:
            amount = re.search(MONEY + r'\s*$', before)
            if not amount: continue
            line = before.splitlines()[-1]
            field = 'ops_total' if re.search(r'\btotal\b', line, re.I) else 'ops_daily_rate'
            value, quote = _amount(amount[1]), amount[0] + note
        if result[field] is not None and result[field] != value: raise _invalid()
        result[field] = value; citations.append((field, quote))
    return result, citations


def _assemble(claim_id, documents, assignments, hr):
    result = {'claim_id': claim_id, 'tour_code': None, 'tour_leader_id': None, 'days': None,
              'region': None, 'hr_status': None, 'scheduled_departure': None, 'rooming_guests': None,
              'claimed_amount': None, 'ops_status': None, 'ops_daily_rate': None, 'ops_total': None,
              'replaces_claim_id': None, 'issues': [], 'citations': [], 'sections': [], 'input_fingerprint': ''}
    citations, issues = result['citations'], result['issues']
    for document in documents:
        issues.extend(document['issues'])
        result['sections'].append({k: document[k] for k in ('document', 'page', 'kind', 'text')})
    claim_docs = [d for d in documents if d['kind'] == 'claim']
    for kind, reason in [('claim', 'MISSING_CLAIM_DOCUMENT'), ('manifest', 'MISSING_MANIFEST'), ('rooming', 'MISSING_ROOMING_LIST'), ('boarding', 'MISSING_BOARDING_PASSES')]:
        if not any(d['kind'] == kind for d in documents): issues.append(reason)
        elif sum(d['kind'] == kind for d in documents) > 1: issues.append('DUPLICATE_DOCUMENT_TYPE')
    codes = set().union(*(d['codes'] for d in documents))
    if len(codes) != 1: issues.append('CONFLICTING_TOUR_CODES' if codes else 'MISSING_TOUR_CODE')
    else:
        result['tour_code'] = code = codes.pop()
        assignment = assignments.get(code)
        if assignment is None: issues.append('MISSING_TOUR_ASSIGNMENT')
        else:
            leader = assignment.get('tour_leader_id')
            result.update(tour_leader_id=leader, region=code[:2])
            days = re.search(r'\b(\d+)D\d+N\b', assignment.get('tour_name', ''), re.I)
            if days and 1 <= int(days[1]) <= 365: result['days'] = int(days[1])
            else: issues.append('MISSING_TOUR_DAYS')
            citations.append(_citation('days', 'tour_assignments.csv', assignment.get('tour_name', ''), None))
            status = hr.get(leader, {}).get('status', '').casefold()
            if status in ('staff', 'freelancer'): result['hr_status'] = status
            else: issues.append('MISSING_HR_STATUS')
            citations.append(_citation('hr_status', 'hr_tour_leaders.csv', f'{leader},{status}', None))
    for document in documents:
        for field, quote_key in [('scheduled_departure', 'schedule_quote'), ('rooming_guests', 'total_quote')]:
            if field in document:
                result[field] = document[field]; citations.append(_citation(field, document['document'], document[quote_key]))
    if len(claim_docs) == 1:
        document = claim_docs[0]
        text = document['text']
        result['claimed_amount'], quotes, conflict = _claim_amount(text)
        for quote in quotes: citations.append(_citation('claimed_amount', document['document'], quote))
        if conflict: issues.append('CONFLICTING_CLAIMED_AMOUNTS')
        ops, ops_quotes = _ops(text); result.update(ops)
        for field, quote in ops_quotes: citations.append(_citation(field, document['document'], quote))
        if result['ops_total'] is not None and not conflict: result['claimed_amount'] = result['ops_total']
        if result['claimed_amount'] is None and not conflict: issues.append('MISSING_CLAIMED_AMOUNT')
        if re.search(r'\bcorrected\b|\breplaces?\b|\bsupersedes?\b|instead of', text, re.I):
            replacement_sentences = list(re.finditer(r'[^\n]*(?:instead of|\breplaces?\b|\bsupersedes?\b)[^\n]*', text, re.I))
            explicit_prior_ids = set()
            for sentence in replacement_sentences:
                citations.append(_citation('replaces_claim_id', document['document'], sentence[0]))
                relation = re.search(r'(?:instead of|\breplaces?\b|\bsupersedes?\b)(.*)', sentence[0], re.I)
                explicit_prior_ids.update(m.upper() for m in re.findall(r'\bC-\d+\b', relation[1], re.I))
            if len(explicit_prior_ids) == 1: result['replaces_claim_id'] = explicit_prior_ids.pop()
            elif len(explicit_prior_ids) > 1: issues.append('AMBIGUOUS_CORRECTION')
            # Infer a same-tour predecessor only when no prior ID is supplied.
            result['_corrected'] = not bool(explicit_prior_ids) and result['replaces_claim_id'] is None
    result['issues'] = sorted(set(issues))
    return result


def load_pack(path=DEFAULT_PACK, *, claim_ids=None):
    """Load reference data and privacy-minimized claims without checked answers.

    Accept a data-pack directory/ZIP or the portable role ZIP containing it.
    Malformed archives fail with a safe code; missing claim material is explicit.
    Optional claim IDs are checked against member names before evidence reads.
    Excluded PDFs are never opened, and returned claims retain corpus order so
    caller ordering cannot change correction/replacement authority.
    """
    try:
        selected = None
        if claim_ids is not None:
            if (type(claim_ids) not in (list, tuple) or not 1 <= len(claim_ids) <= 1000
                    or any(type(claim_id) is not str or len(claim_id) > 128
                           or re.fullmatch(r'C-[0-9]+', claim_id) is None for claim_id in claim_ids)
                    or len(set(claim_ids)) != len(claim_ids)):
                raise _invalid()
            selected = frozenset(claim_ids)
        with ExitStack() as stack:
            source = _source(path, stack)
            corpus_ids, documents = set(), []
            for name in sorted(source.entries):
                match = re.fullmatch(r'claims/(C-\d+)/[^/]+\.pdf', name, re.I)
                if match:
                    claim_id = match[1].upper()
                    corpus_ids.add(claim_id)
                    if selected is None or claim_id in selected:
                        documents.append((claim_id, name))
            if not corpus_ids or selected is not None and not selected <= corpus_ids:
                raise _invalid()
            policy = _policy(source)
            assignments = _csv(source, 'tour_assignments.csv', 'tour_code')
            hr = _csv(source, 'hr_tour_leaders.csv', 'tour_leader_id')
            grouped = {}
            for claim_id, name in documents:
                grouped.setdefault(claim_id, []).append(_pdf(source.read(name), name))
            if not grouped: raise _invalid()
            claims = [_assemble(claim_id, documents, assignments, hr) for claim_id, documents in sorted(grouped.items())]
            for index, claim in enumerate(claims):
                if claim.pop('_corrected', False):
                    previous = [c for c in claims[:index] if c['tour_code'] == claim['tour_code']]
                    if len(previous) == 1: claim['replaces_claim_id'] = previous[0]['claim_id']
                    else: claim['issues'].append('AMBIGUOUS_CORRECTION')
                material = {'claim': {k: v for k, v in claim.items() if k != 'input_fingerprint'}, 'policy': policy}
                claim['input_fingerprint'] = hashlib.sha256(json.dumps(material, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
            source_sha256 = hashlib.sha256(json.dumps(source.digests, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
            metadata = {'classification': 'fictional_benchmark', 'claim_count': len(claims),
                        'tour_count': len(assignments), 'hr_count': len(hr), 'labels_loaded': False,
                        'claimed_tour_count': len({c['tour_code'] for c in claims if c['tour_code']}),
                        'source_sha256': source_sha256, 'source_fingerprint_scope': 'consumed_label_free_members',
                        'projection_version': 'safe-pack-v1'}
            if selected is not None:
                metadata.update(selected_claim_ids=[claim['claim_id'] for claim in claims],
                                corpus_claim_count=len(corpus_ids))
            return {'metadata': metadata, 'policy': policy, 'claims': claims}
    except (BadZipFile, PdfReadError, KeyError, OSError, ET.ParseError, UnicodeError, TypeError, IndexError):
        raise _invalid() from None
