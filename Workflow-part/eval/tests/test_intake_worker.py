"""Real PDF normalization + durable intake + Finance authority; no network."""
from dataclasses import dataclass
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from eval.tests.test_workflow_pack import fixture_files, pdf_lines, write_pack
from poc.wayfarer_intake.normalize import References, project, unpack, ArrivalError
from poc.wayfarer_intake.worker import IntakeWorker
from poc.wayfarer_poc.application import Application
from poc.wayfarer_poc.common import AppUser
from poc.wayfarer_workflow import pack as loader
from poc.wayfarer_workflow.store import canonical


@dataclass
class Submission:
    source: str = 'drive'
    external_id: str = 'folder-1'
    claim_id: str = 'C-1001'
    version: str = '1'
    error: str | None = None


class Sources:
    def __init__(self, files):
        self.files, self.items, self.errors = files, [Submission()], {}
    def status(self):
        return [{'source': 'drive', 'configured': True, 'state': 'Ready'}]
    def discover(self):
        return self.items
    def download(self, _submission):
        return self.files


class IntakeWorkerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        files = fixture_files()
        refpath = self.path / 'reference.zip'; write_pack(refpath, files)
        original = loader._Source.read
        def reference_only(source, name):
            if name.startswith('claims/') or name.endswith('checked_claims.csv'):
                raise AssertionError('Runtime reference source read claim evidence or labels')
            return original(source, name)
        with patch.object(loader._Source, 'read', reference_only):
            self.refs = References(refpath)
        self.files = {Path(k).name: v for k, v in files.items() if k.startswith('claims/')}
        self.app = Application(self.path / 'live.sqlite')
        self.app.configure_intake_session('live-demo', ['C-1001'])
        self.finance = AppUser('fo', 'finance', 'Finance', 'finance')
        self.sources = Sources(self.files)
        self.sends = []
        parent = self
        class Extractor:
            version = 'mock-live-v1'
            configuration_fingerprint = None
            usage = {'external_calls': 1, 'model_input_tokens': 12, 'model_output_tokens': 4}
            def extract(self, claim):
                parent.sends.append(claim)
                return claim
        self.factory = Extractor
        self.worker = IntakeWorker(self.app, self.sources, self.refs, Extractor, expected_ids=['C-1001'])

    def _accept_new_id(self, source):
        self.app.configure_intake_session('live-demo')
        self.sources.items = [Submission(source=source, claim_id='C-9999')]
        worker = IntakeWorker(self.app, self.sources, self.refs, self.factory)
        self.assertTrue(worker.poll_once())
        claims = self.app.queue_view(self.finance)['claims']
        self.assertEqual([c['claim_id'] for c in claims], ['C-9999'])
        self.assertIsNone(claims[0]['active_batch'])
        self.assertEqual(len(self.sends), 1)
        self.sources.items.append(Submission(source='gmail' if source == 'drive' else 'drive', external_id='other', claim_id='C-9999'))
        worker.poll_once()
        self.assertEqual(len(self.sends), 1)
        self.assertEqual(len(self.app.queue_view(self.finance)['claims']), 1)
        status = self.app.intake_status(self.finance)
        self.assertIsNone(status['expected_count'])
        self.assertIsNone(status['pending_count'])
        self.assertEqual(status['arrived_count'], 1)

    def test_email_id_is_resolved_from_pdf_without_subject_id(self):
        self.app.configure_intake_session('live-demo')
        self.files['claim.pdf'] = pdf_lines(['Claim C-9998 EU-TST-2610-A', 'Total claimed $800.00'])
        self.sources.items = [Submission(source='gmail', claim_id='')]
        worker = IntakeWorker(self.app, self.sources, self.refs, self.factory)
        worker.poll_once()
        self.assertEqual(self.app.queue_view(self.finance)['claims'][0]['claim_id'], 'C-9998')
        self.assertEqual(worker.status()['submissions'][0]['claim_id'], 'C-9998')

    def test_email_without_any_id_gets_stable_tracking_id_and_deduplicates(self):
        self.app.configure_intake_session('live-demo')
        self.sources.items = [Submission(source='gmail', claim_id='')]
        worker = IntakeWorker(self.app, self.sources, self.refs, self.factory)
        worker.poll_once()
        claims = self.app.queue_view(self.finance)['claims']
        self.assertEqual(len(claims), 1)
        self.assertRegex(claims[0]['claim_id'], r'^C-[0-9]+$')
        self.sources.items.append(Submission(source='gmail', external_id='second-email', claim_id=''))
        worker.poll_once()
        self.assertEqual(len(self.sends), 1)
        self.assertEqual(len(self.app.queue_view(self.finance)['claims']), 1)
        self.assertIn('duplicate', [item['state'] for item in worker.status()['submissions']])

    def test_new_drive_id_is_accepted_without_expected_set(self):
        self._accept_new_id('drive')

    def test_new_email_id_is_accepted_without_expected_set(self):
        self._accept_new_id('gmail')

    def test_open_session_preserves_existing_arrivals_and_retries_only_old_id_rejections(self):
        self.sources.items = [Submission(claim_id='C-9999')]
        self.worker.poll_once()
        self.assertEqual(self.sends, [])
        self.app.configure_intake_session('live-demo')
        worker = IntakeWorker(self.app, self.sources, self.refs, self.factory)
        worker.poll_once()
        before = self.app.queue_view(self.finance)['claims'][0]['revision_token']
        self.app.configure_intake_session('live-demo')
        worker = IntakeWorker(self.app, self.sources, self.refs, self.factory)
        worker.poll_once()
        self.assertEqual(len(self.sends), 1)
        self.assertEqual(self.app.queue_view(self.finance)['claims'][0]['revision_token'], before)

    def test_open_intake_still_rejects_invalid_ids_and_mismatched_documents(self):
        for cid in ('../claim', '', 'C-1001/../other'):
            with self.subTest(cid=cid), self.assertRaisesRegex(ArrivalError, 'INVALID_CLAIM_ID'):
                project(cid, self.files, self.refs)
        self.files['claim.pdf'] = pdf_lines(['Claim C-1002 EU-TST-2610-A', 'Total claimed $800.00'])
        with self.assertRaisesRegex(ArrivalError, 'CLAIM_PACKAGE_MISMATCH'):
            project('C-9999', self.files, self.refs)

    def test_actual_arrival_reaches_finance_no_autoapproval_and_no_old_answers(self):
        self.files['claim.pdf'] = pdf_lines(['Allowance claim EU-TST-2610-A', 'Total claimed $800.00'])
        self.assertEqual(self.app.queue_view(self.finance)['claims'], [])
        self.assertTrue(self.worker.poll_once())
        queue = self.app.queue_view(self.finance)
        self.assertEqual(len(queue['claims']), 1)
        claim = queue['claims'][0]
        self.assertEqual(claim['input']['claimed_amount'], '800.00')
        self.assertEqual(claim['calculation']['calculated_amount'], '820.00')
        self.assertIsNone(claim['active_batch'])
        self.assertNotEqual(claim['run_id'], 'live-demo')
        self.assertEqual(len(self.sends), 1)
        sent = canonical(self.sends)
        for private in ('PRIVATE_GUEST_SENTINEL', 'SENSITIVE_PASSENGER_SENTINEL', 'SENSITIVE_ETICKET_SENTINEL'):
            self.assertNotIn(private, sent)
        self.assertEqual(self.worker.status()['counts']['review'], 1)

    def test_arrival_keeps_original_pdfs_for_finance_without_sending_them_to_model(self):
        self.worker.poll_once()
        claim = self.app.queue_view(self.finance)['claims'][0]
        detail = self.app.claim_view(self.finance, claim['run_id'], claim['claim_id'])
        doc = next(doc for doc in detail['documents'] if doc['kind'] == 'rooming')
        self.assertIn('original', doc, 'Actual arrivals must retain their original PDFs')
        self.assertEqual(self.app.document_file(self.finance, doc['document_id'], doc['digest']), self.files['rooming.pdf'])
        self.assertNotIn('PRIVATE_GUEST_SENTINEL', canonical(self.sends))
        self.assertNotIn('PRIVATE_GUEST_SENTINEL', canonical(self.worker.status()))

    def test_originals_survive_worker_restart_and_admission_recovery(self):
        with patch.object(self.app, 'admit_arrival', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.worker.poll_once()
        self.files.clear()
        restarted = IntakeWorker(self.app, self.sources, self.refs, self.factory, expected_ids=['C-1001'])
        restarted.poll_once()
        self.assertEqual(len(self.sends), 1)
        claim = self.app.queue_view(self.finance)['claims'][0]
        detail = self.app.claim_view(self.finance, claim['run_id'], claim['claim_id'])
        docs = [doc for doc in detail['documents'] if doc.get('original')]
        self.assertEqual(len(docs), 4, 'Recovery must use durable originals without downloading or extracting again')
        for doc in docs:
            self.assertTrue(self.app.document_file(self.finance, doc['document_id'], doc['digest']).startswith(b'%PDF-'))

    def test_restart_and_cross_channel_duplicate_do_not_send_or_append_again(self):
        self.worker.poll_once()
        self.sources.items.append(Submission('gmail', 'message-1'))
        restarted = IntakeWorker(self.app, self.sources, self.refs, self.factory, expected_ids=['C-1001'])
        restarted.poll_once()
        self.assertEqual(len(self.sends), 1)
        self.assertEqual(len(self.app.queue_view(self.finance)['claims']), 1)
        self.assertIn('duplicate', [s['state'] for s in restarted.status()['submissions']])

    def test_partial_upload_waits_new_version_completes_without_early_send(self):
        boarding = self.files.pop('boarding.pdf')
        self.worker.poll_once()
        self.assertEqual(self.worker.status()['counts']['waiting'], 1)
        self.assertEqual(self.sends, [])
        self.assertEqual(self.app.queue_view(self.finance)['claims'], [])
        self.files['boarding.pdf'] = boarding
        self.sources.items[0].version = '2'
        self.worker.poll_once()
        self.assertEqual(len(self.sends), 1)
        self.assertEqual(len(self.app.queue_view(self.finance)['claims']), 1)

    def test_changed_source_cannot_overwrite_finance_or_spend_again(self):
        self.worker.poll_once()
        before = self.app.queue_view(self.finance)['claims'][0]['revision_token']
        self.files['claim.pdf'] = pdf_lines(['Allowance claim EU-TST-2610-A', 'Total claimed $900.00'])
        self.sources.items[0].version = '2'
        self.worker.poll_once()
        self.assertEqual(len(self.sends), 1)
        self.assertEqual(self.app.queue_view(self.finance)['claims'][0]['revision_token'], before)
        self.assertIn('SOURCE_CHANGE_REQUIRES_NEW_SESSION', [s['error'] for s in self.worker.status()['submissions']])

    def test_durable_predictions_recover_after_admission_interrupt_without_resend(self):
        with patch.object(self.app, 'admit_arrival', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.worker.poll_once()
        self.assertEqual(len(self.sends), 1)
        self.worker.poll_once()
        self.assertEqual(len(self.sends), 1)
        self.assertEqual(len(self.app.queue_view(self.finance)['claims']), 1)

    def test_saved_family_failure_recovers_without_another_extraction(self):
        from poc.wayfarer_workflow.store import WorkflowError
        with patch.object(self.app, 'admit_arrival', side_effect=WorkflowError('INCOMPLETE_CLAIM_FAMILY')):
            self.worker.poll_once()
        self.assertEqual(len(self.sends), 1)
        self.worker.poll_once()
        self.assertEqual(len(self.sends), 1)
        self.assertEqual(len(self.app.queue_view(self.finance)['claims']), 1)

    def test_interrupted_provider_outcome_is_explicit_and_not_resent(self):
        class Interrupted:
            def extract(self, claim):
                raise KeyboardInterrupt()
        self.worker.extractor_factory = Interrupted
        with self.assertRaises(KeyboardInterrupt):
            self.worker.poll_once()
        self.worker.extractor_factory = self.factory
        self.worker.poll_once()
        self.assertEqual(self.sends, [])
        self.assertEqual(self.worker.status()['submissions'][0]['state'], 'uncertain')

    def test_outside_claim_is_rejected_before_download(self):
        self.sources.items = [Submission(claim_id='C-9999')]
        with patch.object(self.sources, 'download', side_effect=AssertionError('unexpected read')):
            self.worker.poll_once()
        self.assertEqual(self.worker.status()['submissions'][0]['error'], 'CLAIM_OUTSIDE_DEMO_SET')

    def test_lease_prevents_two_workers_processing_same_pending_source(self):
        first = IntakeWorker(self.app, self.sources, self.refs, self.factory, expected_ids=['C-1001'])
        self.assertTrue(first._lease())
        self.assertFalse(self.worker.poll_once())
        self.assertEqual(self.sends, [])

    def test_download_retry_never_sends_until_actual_bytes_available(self):
        with patch.object(self.sources, 'download', side_effect=ValueError('GOOGLE_RATE_LIMITED')):
            self.worker.poll_once()
        self.assertEqual(self.sends, [])
        self.worker.poll_once()
        self.assertEqual(len(self.sends), 1)

    def test_bad_archives_and_mixed_claims_fail_without_parsing(self):
        from io import BytesIO
        from zipfile import ZipFile
        for name in ('../claim.pdf', '/claim.pdf', 'C-9999/claim.pdf', 'checked_claims.csv'):
            buffer = BytesIO()
            with ZipFile(buffer, 'w') as archive:
                archive.writestr(name, b'unsafe')
            with self.subTest(name=name), self.assertRaises(ArrivalError):
                unpack('C-1001', {'C-1001.zip': buffer.getvalue()})

    def test_embedded_wrong_claim_id_cannot_be_admitted_under_folder_or_subject(self):
        with self.assertRaisesRegex(ArrivalError, 'CLAIM_PACKAGE_MISMATCH'):
            unpack('C-1001', {'claim_C-1002.pdf': self.files['claim.pdf']})
        self.files['claim.pdf'] = pdf_lines(['Claim C-1002 EU-TST-2610-A', 'Total claimed $800.00'])
        self.worker.poll_once()
        self.assertEqual(self.sends, [])
        self.assertEqual(self.app.queue_view(self.finance)['claims'], [])
        self.assertEqual(self.worker.status()['submissions'][0]['error'], 'CLAIM_PACKAGE_MISMATCH')

    def test_lost_download_lease_prevents_provider_send(self):
        original = self.sources.download
        def lost_lease(submission):
            with self.app._tx() as db:
                db.execute("UPDATE intake_lease SET owner='another-worker'")
            return original(submission)
        with patch.object(self.sources, 'download', lost_lease):
            self.worker.poll_once()
        self.assertEqual(self.sends, [])

    def test_post_provider_failure_cannot_trigger_new_send_via_new_remote_version(self):
        with patch.object(self.app, 'admit_arrival', side_effect=ValueError('ADMISSION_FAILED')):
            self.worker.poll_once()
        self.sources.items[0].version = '2'
        self.worker.poll_once()
        self.assertEqual(len(self.sends), 1)
        self.assertEqual(self.app.queue_view(self.finance)['claims'], [])


if __name__ == '__main__':
    unittest.main()
