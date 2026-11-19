"""Actual label-free pack documents through both intake channels; no provider calls."""
from contextlib import ExitStack
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from poc.wayfarer_intake.normalize import References
from poc.wayfarer_intake.worker import IntakeWorker
from poc.wayfarer_poc.application import Application
from poc.wayfarer_workflow.pack import DEFAULT_PACK, _source, load_pack
from poc.wayfarer_workflow.runner import build_batch
from eval.tests.test_intake_worker import Sources, Submission


class PackFormatsTests(unittest.TestCase):
    def test_all_pack_claims_via_email_and_drive_flat_and_zip(self):
        expected = {c['claim_id']: c for c in build_batch(load_pack())['claims']}
        with ExitStack() as stack:
            source = _source(DEFAULT_PACK, stack)
            packets = {cid: {Path(name).name: source.read(name) for name in source.entries
                            if name.startswith('claims/' + cid + '/') and name.endswith('.pdf')}
                       for cid in expected}
        for channel in ('gmail', 'drive'):
            for reverse in (False, True):
                with self.subTest(channel=channel, reverse=reverse), tempfile.TemporaryDirectory() as directory:
                    app = Application(Path(directory) / 'state.sqlite')
                    app.configure_intake_session('formats')
                    sources = Sources({})
                    worker = IntakeWorker(app, sources, References(DEFAULT_PACK), lambda: None)
                    for index, cid in enumerate(sorted(packets, reverse=reverse)):
                        files = packets[cid]
                        if index % 2:
                            stream = BytesIO()
                            with ZipFile(stream, 'w') as archive:
                                for name, content in files.items():
                                    archive.writestr(cid + '/' + name, content)
                            files = {cid + '.zip': stream.getvalue()}
                        sources.files = files
                        sources.items = [Submission(source=channel, external_id=cid, claim_id=cid)]
                        worker.poll_once()
                    with app._tx() as db:
                        arrivals = list(db.execute('SELECT claim_id,run_id FROM app_intake_arrivals'))
                        self.assertEqual(len(arrivals), 30)
                        for row in arrivals:
                            claim = app._claim(db, row['run_id'], row['claim_id'])
                            result = claim['calculation']
                            self.assertEqual(result['status'], expected[row['claim_id']]['status'], row['claim_id'])
                            self.assertEqual(result['calculated_amount'], expected[row['claim_id']]['calculated_amount'], row['claim_id'])
                            self.assertFalse(claim['reconciliation_required'], row['claim_id'])
                        self.assertEqual(db.execute("SELECT count(*) FROM intake_jobs WHERE state='failed'").fetchone()[0], 0)

    def test_correction_approval_and_export_bind_the_family(self):
        from poc.wayfarer_poc.common import AppUser
        from eval.tests.test_poc_intake import receipt
        from poc.wayfarer_workflow.store import WorkflowError
        from poc.wayfarer_workflow.identity import Principal
        with tempfile.TemporaryDirectory() as directory:
            app = Application(Path(directory) / 'state.sqlite')
            app.configure_intake_session('correction')
            officer = AppUser('fo', 'finance', 'Finance', 'finance')
            records = {}
            for cid in ('C-0905', 'C-0907'):
                pack = load_pack(claim_ids=[cid])
                records[cid] = app.admit_arrival(pack, predictions=build_batch(pack), receipt=receipt(pack))
            current = app.claim_view(officer, records['C-0907']['run_id'], 'C-0907')
            self.assertEqual(current['calculation']['calculated_amount'], '480.00')
            review = app.prepare_review(officer, {'run_id': records['C-0907']['run_id'], 'claim_id': 'C-0907',
                'expected_revision': current['revision_token'], 'operation_key': 'review-correction'})
            result = app.review_decision(officer, {'batch_id': review['batch']['batch_id'],
                'digest': review['batch']['digest'], 'decision': 'approve', 'consent': True,
                'operation_key': 'approve-correction'})
            self.assertIsNone(result['export_error'])
            self.assertEqual(result['handoff'], 'Exported')
            # A change to a family member invalidates the exported snapshot.
            original = app.claim_view(officer, records['C-0905']['run_id'], 'C-0905')
            app.harness.correct(records['C-0905']['run_id'], 'C-0905', {'claimed_amount': '541.00'},
                original['revision_token'], Principal('corrector', 'Corrector', {'correct'}), 'change-peer', 'EVIDENCE_CORRECTION')
            with app._tx() as db:
                batch = app.harness._batch(db, review['batch']['batch_id'])
                with self.assertRaisesRegex(WorkflowError, 'STALE_SNAPSHOT'):
                    app.harness._fresh(db, batch)

    def test_previously_exported_original_requires_reconciliation(self):
        from poc.wayfarer_poc.common import AppUser
        from eval.tests.test_poc_intake import receipt
        with tempfile.TemporaryDirectory() as directory:
            app = Application(Path(directory) / 'state.sqlite')
            app.configure_intake_session('exported-original')
            officer = AppUser('fo', 'finance', 'Finance', 'finance')
            pack = load_pack(claim_ids=['C-0905'])
            original = app.admit_arrival(pack, predictions=build_batch(pack), receipt=receipt(pack))
            current = app.claim_view(officer, original['run_id'], 'C-0905')
            prepared = app.prepare_review(officer, {'run_id': original['run_id'], 'claim_id': 'C-0905',
                'expected_revision': current['revision_token'], 'operation_key': 'prepare-old'})
            app.review_decision(officer, {'batch_id': prepared['batch']['batch_id'],
                'digest': prepared['batch']['digest'], 'decision': 'approve', 'consent': True,
                'operation_key': 'approve-old'})
            pack = load_pack(claim_ids=['C-0907'])
            correction = app.admit_arrival(pack, predictions=build_batch(pack), receipt=receipt(pack))
            current = app.claim_view(officer, correction['run_id'], 'C-0907')
            self.assertTrue(current['reconciliation_required'])

    def test_id_free_correction_before_original_across_channels(self):
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            app = Application(Path(directory) / 'state.sqlite')
            app.configure_intake_session('id-free')
            source = _source(DEFAULT_PACK, stack)
            sources = Sources({})
            worker = IntakeWorker(app, sources, References(DEFAULT_PACK), lambda: None)
            for cid, channel in (('C-0907', 'gmail'), ('C-0905', 'drive')):
                sources.files = {Path(name).name: source.read(name) for name in source.entries
                                 if name.startswith('claims/' + cid + '/') and name.endswith('.pdf')}
                sources.items = [Submission(source=channel, external_id=cid, claim_id='')]
                worker.poll_once()
            with app._tx() as db:
                rows = list(db.execute('SELECT run_id,claim_id FROM app_intake_arrivals'))
                self.assertEqual(len(rows), 2)
                self.assertTrue(all(r['claim_id'] not in ('C-0905', 'C-0907') for r in rows))
                claims = [app._claim(db, r['run_id'], r['claim_id']) for r in rows]
                self.assertEqual(sorted(c['calculation']['status'] for c in claims), ['ReviewReady', 'Superseded'])
                self.assertEqual(sorted(c['calculation']['calculated_amount'] for c in claims), ['0.00', '480.00'])
