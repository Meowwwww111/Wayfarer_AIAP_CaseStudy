"""Label-free import and privacy projections for fictional workflow packs."""
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
import json
import logging
from pathlib import Path
import sys
import tempfile
import unittest
import warnings
from unittest.mock import patch
from zipfile import ZipFile

from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, TextStringObject


def pdf_lines(lines):
    """Separate PDF text operators make the sensitive-table boundary observable."""
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject({NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/Type1'), NameObject('/BaseFont'): NameObject('/Helvetica')})
    page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({NameObject('/F1'): writer._add_object(font)})})
    commands = []
    for index, line in enumerate(lines):
        escaped = line.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
        commands.append(f'BT /F1 10 Tf 50 {750-index*15} Td ({escaped}) Tj ET')
    stream = DecodedStreamObject(); stream.set_data('\n'.join(commands).encode('latin-1'))
    page[NameObject('/Contents')] = writer._add_object(stream)
    output = BytesIO(); writer.write(output)
    return output.getvalue()


def rate_sheet():
    cells = {'A6': 'Asia', 'B6': '70', 'C6': '60', 'A7': 'Australia', 'B7': '85', 'C7': '70', 'A8': 'Europe', 'B8': '95', 'C8': '80', 'C12': '60', 'C13': '100'}
    rows = []
    for row in (6, 7, 8, 12, 13):
        contents = ''.join(f'<c r="{key}" t="inlineStr"><is><t>{value}</t></is></c>' for key, value in cells.items() if int(key[1:]) == row)
        rows.append(f'<row r="{row}">{contents}</row>')
    result = BytesIO()
    with ZipFile(result, 'w') as z:
        z.writestr('xl/worksheets/sheet1.xml', '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>' + ''.join(rows) + '</sheetData></worksheet>')
    return result.getvalue()


def fixture_files(claim_text=None):
    return {
        'tour_assignments.csv': b'tour_code,tour_name,tour_leader_id\nEU-TST-2610-A,Example 9D7N,TL-1001\n',
        'hr_tour_leaders.csv': b'tour_leader_id,name,status\nTL-1001,Example Leader,freelancer\nTL-1002,Other Leader,staff\n',
        'master_rate_sheet.xlsx': rate_sheet(),
        'allowance_policy.md': b'Policy FIN-07 - Version 3 - Fictional training policy\n',
        'claims/C-1001/claim.pdf': pdf_lines(claim_text or ['Allowance claim EU-TST-2610-A', 'Daily allowance 9 days x $80 = $720.00', 'Total claimed $720.00']),
        'claims/C-1001/manifest.pdf': pdf_lines(['GROUP MANIFEST', 'Tour EU-TST-2610-A', 'Route SIN-FRA', 'Scheduled departure: 2 OCT 2026 23:55', 'Actual departure: 3 OCT 2026 00:40', 'No.', 'Passport No.', 'X1234567Z SENSITIVE_PASSENGER_SENTINEL']),
        'claims/C-1001/rooming.pdf': pdf_lines(['GROUP ROOMING LIST', 'EU-TST-2610-A', 'Guest name', 'PRIVATE_GUEST_SENTINEL', 'Total 31 guests in 16 rooms']),
        'claims/C-1001/boarding.pdf': pdf_lines(['BOARDING PASS', 'OUTBOUND SIN-FRA', 'ETKT SENSITIVE_ETICKET_SENTINEL']),
        'checked_claims.csv': b'NEVER_READ_TEST_LABELS',
    }


def write_pack(path, files, outer=False):
    data = BytesIO()
    with ZipFile(data, 'w') as z:
        for name, content in files.items(): z.writestr('data-pack/' + name, content)
    if outer:
        with ZipFile(path, 'w') as z: z.writestr('role/Sources/data-pack-fixture.zip', data.getvalue())
    else: path.write_bytes(data.getvalue())


class WorkflowPackTests(unittest.TestCase):
    def load(self, files=None, *, outer=False):
        from poc.wayfarer_workflow.pack import load_pack
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'pack.zip'
            write_pack(path, files or fixture_files(), outer)
            return load_pack(path)

    def test_reference_join_uses_tour_code_and_hr_id_not_names(self):
        result = self.load()
        claim = result['claims'][0]
        self.assertEqual((claim['tour_code'], claim['tour_leader_id'], claim['days'], claim['region'], claim['hr_status']), ('EU-TST-2610-A', 'TL-1001', 9, 'EU', 'freelancer'))
        self.assertEqual(claim['claimed_amount'], '720.00')
        self.assertEqual(result['policy']['daily_rates']['EU']['freelancer'], '80.00')
        self.assertEqual(len(claim['input_fingerprint']), 64)

    def test_manifest_stops_before_passenger_table_and_other_documents_are_projected(self):
        result = self.load()
        claim = result['claims'][0]
        self.assertEqual(claim['scheduled_departure'], '23:55')
        self.assertEqual(claim['rooming_guests'], 31)
        output = json.dumps(result)
        for sentinel in ('SENSITIVE_PASSENGER_SENTINEL', 'X1234567Z', 'PRIVATE_GUEST_SENTINEL', 'SENSITIVE_ETICKET_SENTINEL'):
            self.assertNotIn(sentinel, output)
        self.assertTrue(any(c['field'] == 'scheduled_departure' and c['page'] == 1 for c in claim['citations']))

    def test_label_file_is_never_opened_even_in_outer_role_archive(self):
        original = ZipFile.read
        def guarded_read(archive, name, *args, **kwargs):
            filename = name.filename if hasattr(name, 'filename') else str(name)
            if filename.endswith('checked_claims.csv'): raise AssertionError('answer labels were opened')
            return original(archive, name, *args, **kwargs)
        with patch.object(ZipFile, 'read', guarded_read): result = self.load(outer=True)
        self.assertEqual(len(result['claims']), 1)

    def test_missing_supporting_documents_are_explicit(self):
        files = fixture_files(); del files['claims/C-1001/rooming.pdf']
        claim = self.load(files)['claims'][0]
        self.assertIsNone(claim['rooming_guests'])
        self.assertIn('MISSING_ROOMING_LIST', claim['issues'])

    def test_missing_total_sums_claim_items_not_rates_or_times(self):
        files = fixture_files(['Claim EU-TST-2610-A', 'Daily allowance: 9 x 80.00 = 720.00', 'Post-midnight allowance: 60.00', 'Large group: n/a (31 pax)'])
        self.assertEqual(self.load(files)['claims'][0]['claimed_amount'], '780.00')

    def test_ops_notes_identify_new_values_and_keep_exact_note_citations(self):
        files = fixture_files(['Claim EU-TST-2610-A', 'Status: Staff [amended by Ops, was Freelancer]', '9 days x S$100 [amended by Ops, was S$95]', 'Daily allowance 900.00', 'Total', '[amended by Ops, was S$900.00]', 'S$960.00'])
        claim = self.load(files)['claims'][0]
        self.assertEqual((claim['ops_status'], claim['ops_daily_rate'], claim['ops_total']), ('staff', '100.00', '960.00'))
        self.assertTrue(any('amended by Ops' in c['quote'] for c in claim['citations']))
        self.assertNotIn('MISSING_CLAIMED_AMOUNT', claim['issues'])

    def test_claim_form_name_label_is_not_a_manifest_table(self):
        files = fixture_files(['TOUR LEADER CLAIM', 'Name', 'Example Leader', 'Tour', 'EU-TST-2610-A', 'Total', 'S$720.00'])
        claim = self.load(files)['claims'][0]
        self.assertEqual(claim['claimed_amount'], '720.00')
        self.assertEqual(claim['issues'], [])

    def test_manifest_visitor_never_reaches_passenger_rows(self):
        from pypdf._page import PageObject
        original = PageObject.extract_text
        visited_sensitive = []
        def observe(page, *args, **kwargs):
            visitor = kwargs.get('visitor_text')
            self.assertIsNotNone(visitor)
            def observed(text, *visitor_args):
                if 'SENSITIVE_PASSENGER_SENTINEL' in text: visited_sensitive.append(True)
                return visitor(text, *visitor_args)
            kwargs['visitor_text'] = observed
            return original(page, *args, **kwargs)
        with patch.object(PageObject, 'extract_text', observe): self.load()
        self.assertEqual(visited_sensitive, [])

    def test_metadata_records_fictional_benchmark_and_source_fingerprint(self):
        result = self.load()
        self.assertEqual(result['metadata']['classification'], 'fictional_benchmark')
        self.assertEqual(len(result['metadata']['source_sha256']), 64)
        self.assertEqual(result['metadata']['claimed_tour_count'], 1)

    def test_corrected_claim_resolves_same_tour_predecessor(self):
        files = fixture_files()
        for path, content in list(files.items()):
            if path.startswith('claims/C-1001/'):
                files[path.replace('C-1001', 'C-1002')] = content
        files['claims/C-1002/claim.pdf'] = pdf_lines(['CORRECTED claim EU-TST-2610-A', 'Please use this claim instead of the earlier claim.', 'Total $800.00'])
        claims = self.load(files)['claims']
        self.assertEqual(claims[1]['replaces_claim_id'], 'C-1001')
        self.assertTrue(any('instead of' in c['quote'] for c in claims[1]['citations']))

    def test_unsafe_archive_names_and_duplicate_members_are_rejected(self):
        from poc.wayfarer_workflow.pack import load_pack
        for names in (['../escape'], ['data-pack/a', 'data-pack/a']):
            with self.subTest(names=names), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / 'bad.zip'
                with warnings.catch_warnings():
                    warnings.simplefilter('ignore', UserWarning)
                    with ZipFile(path, 'w') as z:
                        for name in names: z.writestr(name, b'irrelevant')
                with self.assertRaisesRegex(ValueError, 'INVALID_PACK'): load_pack(path)

    def test_directory_input_and_missing_safe_manifest_boundary(self):
        from poc.wayfarer_workflow.pack import load_pack
        files = fixture_files(); files['claims/C-1001/manifest.pdf'] = pdf_lines(['GROUP MANIFEST', 'EU-TST-2610-A', 'Scheduled departure 23:55'])
        with tempfile.TemporaryDirectory() as folder:
            for name, content in files.items():
                path = Path(folder) / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(content)
            claim = load_pack(folder)['claims'][0]
        self.assertIsNone(claim['scheduled_departure'])
        self.assertIn('UNSAFE_MANIFEST_HEADER', claim['issues'])

    def test_inbound_manifest_and_passport_row_without_heading_cannot_ground_departure(self):
        variants = [
            ['GROUP MANIFEST', 'EU-TST-2610-A', 'Route FRA-SIN', 'Scheduled departure 01:15', 'No.', 'Passport No.'],
            ['GROUP MANIFEST', 'EU-TST-2610-A', 'Route SIN-FRA', 'Scheduled departure 01:15', 'X1234567Z UNHEADED_PRIVATE_ROW'],
        ]
        for lines in variants:
            with self.subTest(header=lines[:3]):
                files = fixture_files(); files['claims/C-1001/manifest.pdf'] = pdf_lines(lines)
                claim = self.load(files)['claims'][0]
                self.assertIsNone(claim['scheduled_departure'])
                self.assertNotIn('UNHEADED_PRIVATE_ROW', json.dumps(claim))

    def test_conflicting_tour_codes_are_not_joined_to_a_reference_record(self):
        files = fixture_files()
        files['claims/C-1001/rooming.pdf'] = pdf_lines(['GROUP ROOMING LIST', 'AU-TST-2610-B', 'Total 31 guests in 16 rooms'])
        claim = self.load(files)['claims'][0]
        self.assertIn('CONFLICTING_TOUR_CODES', claim['issues'])
        self.assertIsNone(claim['tour_leader_id'])

    def test_twelve_hour_and_compact_schedule_formats_do_not_use_actual_time(self):
        variants = [('Scheduled departure\n12:15 AM', '00:15'), ('Scheduled departure\n12:15 PM', '12:15'),
                    ('STD 0000\nATD 0615', '00:00'), ('ETD: 05:59 LT\nATD 06:10', '05:59'),
                    ('Departs Tuesday 2 October at 5:59 am (scheduled)', '05:59'),
                    ('Scheduled departure 06.00 actual departure 06.04', '06:00')]
        for label, expected in variants:
            with self.subTest(label=label):
                files = fixture_files(); files['claims/C-1001/manifest.pdf'] = pdf_lines(['GROUP MANIFEST', 'EU-TST-2610-A', 'Route SIN-FRA', *label.splitlines(), 'No.', 'Passport No.'])
                self.assertEqual(self.load(files)['claims'][0]['scheduled_departure'], expected)

    def test_ops_total_citation_preserves_source_capitalization(self):
        files = fixture_files(['Claim EU-TST-2610-A', 'TOTAL', '[amended by Ops, was S$900.00]', 'S$960.00'])
        claim = self.load(files)['claims'][0]
        quote = next(c['quote'] for c in claim['citations'] if c['field'] == 'ops_total')
        self.assertEqual(quote, 'TOTAL\n[amended by Ops, was S$900.00]\nS$960.00')

    def test_malformed_pdf_fails_with_safe_code(self):
        files = fixture_files(); files['claims/C-1001/claim.pdf'] = b'PRIVATE_UNPARSEABLE_DOCUMENT'
        with self.assertRaisesRegex(ValueError, '^INVALID_PACK$'): self.load(files)

    def test_conflicting_scheduled_departures_remain_unknown(self):
        files = fixture_files()
        files['claims/C-1001/manifest.pdf'] = pdf_lines([
            'GROUP MANIFEST', 'EU-TST-2610-A', 'Route SIN-FRA',
            'Scheduled departure 01:15', 'Scheduled departure 07:15',
            'No.', 'Passport No.',
        ])
        claim = self.load(files)['claims'][0]
        self.assertIsNone(claim['scheduled_departure'])
        self.assertIn('CONFLICTING_SCHEDULED_DEPARTURE', claim['issues'])

    def test_repeated_equal_schedules_are_not_conflicts(self):
        files = fixture_files()
        files['claims/C-1001/manifest.pdf'] = pdf_lines([
            'GROUP MANIFEST', 'EU-TST-2610-A', 'Route SIN-FRA',
            'Scheduled departure 01:15', 'STD 0115', 'ETD 01:15 LT',
            'No.', 'Passport No.',
        ])
        claim = self.load(files)['claims'][0]
        self.assertEqual(claim['scheduled_departure'], '01:15')
        self.assertNotIn('CONFLICTING_SCHEDULED_DEPARTURE', claim['issues'])

    def test_conflicting_explicit_claim_totals_remain_unknown(self):
        files = fixture_files([
            'Claim EU-TST-2610-A', 'Total claimed $720.00',
            'Amount claimed $900.00',
        ])
        claim = self.load(files)['claims'][0]
        self.assertIsNone(claim['claimed_amount'])
        self.assertIn('CONFLICTING_CLAIMED_AMOUNTS', claim['issues'])

    def test_repeated_equal_claim_totals_are_not_conflicts(self):
        files = fixture_files([
            'Claim EU-TST-2610-A', 'Total claimed $720.00',
            'Amount claimed S$720',
        ])
        claim = self.load(files)['claims'][0]
        self.assertEqual(claim['claimed_amount'], '720.00')
        self.assertNotIn('CONFLICTING_CLAIMED_AMOUNTS', claim['issues'])

    def test_ops_previous_total_does_not_create_a_current_total_conflict(self):
        files = fixture_files([
            'Claim EU-TST-2610-A',
            'TOTAL $960.00 [amended by Ops, was S$900.00]',
            'Amount claimed $960.00',
        ])
        claim = self.load(files)['claims'][0]
        self.assertEqual(claim['claimed_amount'], '960.00')
        self.assertEqual(claim['ops_total'], '960.00')
        self.assertNotIn('CONFLICTING_CLAIMED_AMOUNTS', claim['issues'])

    def test_explicit_unknown_replacement_is_preserved_for_rules_validation(self):
        from poc.wayfarer_workflow.rules import calculate_batch
        files = fixture_files()
        for path, content in list(files.items()):
            if path.startswith('claims/C-1001/'):
                files[path.replace('C-1001', 'C-1002')] = content
        files['claims/C-1002/claim.pdf'] = pdf_lines([
            'CORRECTED claim EU-TST-2610-A',
            'This replaces C-9999.', 'Total $800.00',
        ])
        pack = self.load(files)
        claim = pack['claims'][1]
        self.assertEqual(claim['replaces_claim_id'], 'C-9999')
        self.assertTrue(any(c['field'] == 'replaces_claim_id' and c['quote'] == 'This replaces C-9999.' for c in claim['citations']))
        result = next(r for r in calculate_batch(pack['claims'], pack['policy']) if r['claim_id'] == 'C-1002')
        self.assertEqual(result['status'], 'NeedsInformation')
        self.assertIn('INVALID_REPLACEMENT', result['reasons'])

    def test_malformed_font_cannot_log_document_content_before_safe_visitor(self):
        marker = 'X1234567Z PRIVATE_PASSENGER_SENTINEL'
        files = fixture_files()
        reader = PdfReader(BytesIO(files['claims/C-1001/manifest.pdf']))
        writer = PdfWriter(); writer.clone_document_from_reader(reader)
        font = writer.pages[0]['/Resources']['/Font']['/F1'].get_object()
        font[NameObject('/Encoding')] = DictionaryObject({NameObject('/Differences'): TextStringObject(marker)})
        output = BytesIO(); writer.write(output)
        files['claims/C-1001/manifest.pdf'] = output.getvalue()
        stdout, stderr, logs = StringIO(), StringIO(), StringIO()
        handler = logging.StreamHandler(logs)
        logger = logging.getLogger('pypdf'); logger.addHandler(handler)
        previous_disable = logging.root.manager.disable
        try:
            logging.disable(logging.NOTSET)
            with redirect_stdout(stdout), redirect_stderr(stderr), warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                claim = self.load(files)['claims'][0]
                self.assertEqual(logging.root.manager.disable, logging.NOTSET)
            diagnostics = [stdout.getvalue(), stderr.getvalue(), logs.getvalue(), *(str(w.message) for w in caught)]
            self.assertFalse(any(marker in diagnostic for diagnostic in diagnostics), 'document content escaped parser diagnostics')
            self.assertNotIn(marker, json.dumps(claim))
            self.assertEqual(claim['scheduled_departure'], '23:55')
        finally:
            logger.removeHandler(handler)
            logging.disable(previous_disable)

    def test_parser_failure_discards_diagnostics_and_restores_settings(self):
        from pypdf._page import PageObject
        marker = 'PRIVATE_PARSER_FAILURE_SENTINEL'
        stdout, stderr, logs = StringIO(), StringIO(), StringIO()
        handler = logging.StreamHandler(logs)
        logger = logging.getLogger('pypdf'); logger.addHandler(handler)
        previous_disable = logging.root.manager.disable
        def fail(*args, **kwargs):
            logger.error(marker)
            print(marker)
            print(marker, file=sys.stderr)
            warnings.warn(marker)
            raise RuntimeError(marker)
        try:
            logging.disable(logging.ERROR)
            with redirect_stdout(stdout), redirect_stderr(stderr), warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                previous_filters = warnings.filters[:]
                with patch.object(PageObject, 'extract_text', fail):
                    with self.assertRaisesRegex(ValueError, '^INVALID_PACK$'): self.load()
                self.assertIs(sys.stdout, stdout)
                self.assertIs(sys.stderr, stderr)
                self.assertEqual(logging.root.manager.disable, logging.ERROR)
                self.assertEqual(warnings.filters, previous_filters)
            diagnostics = [stdout.getvalue(), stderr.getvalue(), logs.getvalue(), *(str(w.message) for w in caught)]
            self.assertFalse(any(marker in diagnostic for diagnostic in diagnostics), 'parser failure leaked diagnostics')
        finally:
            logger.removeHandler(handler)
            logging.disable(previous_disable)


if __name__ == '__main__': unittest.main()
