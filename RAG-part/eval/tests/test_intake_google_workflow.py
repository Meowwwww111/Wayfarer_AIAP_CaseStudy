"""Offline Google -> actual PDFs -> durable worker -> personal Finance approval."""
import base64
from copy import deepcopy
import hashlib
from pathlib import Path
import tempfile
import unittest
from urllib.parse import parse_qs

import httpx

from eval.tests.test_workflow_pack import fixture_files, write_pack
from poc.wayfarer_intake.google import GoogleSources
from poc.wayfarer_intake.normalize import REFERENCES, References
from poc.wayfarer_intake.worker import IntakeWorker
from poc.wayfarer_poc.application import Application
from poc.wayfarer_poc.common import AppUser
from poc.wayfarer_workflow.exports import SYNTHETIC_TEMPLATE, validate_workbook
from poc.wayfarer_workflow.store import WorkflowError, canonical


class GoogleWorkflowIntegrationTests(unittest.TestCase):
    def test_cross_channel_arrival_restart_and_personal_approval_export(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture = fixture_files(claim_text=[
                'Allowance claim EU-TST-2610-A', 'Total claimed $820.00'])
            # The runtime reference package contains no archived claims or labels.
            references_path = root / 'references.zip'
            write_pack(references_path, {name: fixture[name] for name in REFERENCES})
            references = References(references_path)
            pdfs = {Path(name).name: data for name, data in fixture.items()
                    if name.startswith('claims/C-1001/')}
            self.assertEqual(set(pdfs), {'claim.pdf', 'manifest.pdf', 'rooming.pdf', 'boarding.pdf'})
            env = {
                'GMAIL_CLIENT_ID': '1234567890-synthetic.apps.googleusercontent.com',
                'GMAIL_CLIENT_SECRET': 'SYNTHETIC_CLIENT_SECRET',
                'GMAIL_REFRESH_TOKEN': 'SYNTHETIC_GMAIL_REFRESH_TOKEN',
                'GMAIL_SCOPES': 'https://www.googleapis.com/auth/gmail.readonly',
                'GMAIL_INTAKE_QUERY': 'subject:"Wayfarer demo" has:attachment -in:spam -in:trash',
                'GMAIL_ACCOUNT_EMAIL': 'demo@example.test',
                'DRIVE_REFRESH_TOKEN': 'SYNTHETIC_DRIVE_REFRESH_TOKEN',
                'DRIVE_FOLDER_ID': 'synthetic_demo_root_folder',
                'DRIVE_ACCOUNT_EMAIL': 'demo@example.test',
                'DRIVE_SCOPES': 'https://www.googleapis.com/auth/drive.readonly',
            }
            folder_id, message_id = 'claim_folder_1001', 'message_1001'
            metadata = {
                'pdf_' + Path(name).stem: {
                    'id': 'pdf_' + Path(name).stem, 'name': name,
                    'mimeType': 'application/pdf', 'size': str(len(data)),
                    'parents': [folder_id], 'version': '1', 'trashed': False,
                    'modifiedTime': '2026-11-19T00:00:00Z',
                    'md5Checksum': hashlib.md5(data, usedforsecurity=False).hexdigest(),
                } for name, data in pdfs.items()
            }
            attachment_names = {'attachment_' + Path(name).stem: name for name in pdfs}
            message = {
                'id': message_id, 'internalDate': '1795046400000',
                'payload': {
                    'mimeType': 'multipart/mixed',
                    'headers': [{'name': 'Subject', 'value': 'Wayfarer demo C-1001'}],
                    'parts': [
                        {'partId': str(index), 'filename': name,
                         'mimeType': 'application/pdf',
                         'body': {'attachmentId': attachment_id, 'size': len(pdfs[name])}}
                        for index, (attachment_id, name) in enumerate(attachment_names.items())
                    ],
                },
            }
            reads = {'drive_documents': 0, 'gmail_attachments': 0}

            def google_response(request):
                path = request.url.path
                # Every outbound operation terminates in this in-memory transport.
                if request.url.host == 'oauth2.googleapis.com':
                    self.assertEqual((request.method, path), ('POST', '/token'))
                    form = parse_qs(request.content.decode())
                    self.assertEqual(form['grant_type'], ['refresh_token'])
                    return httpx.Response(200, json={
                        'access_token': 'SYNTHETIC_OFFLINE_ACCESS',
                        'expires_in': 3600, 'token_type': 'Bearer'})
                self.assertEqual(request.method, 'GET')
                if request.url.host == 'www.googleapis.com':
                    if path.endswith('/about'):
                        return httpx.Response(200, json={'user': {'emailAddress': 'demo@example.test'}})
                    if path.endswith('/files/' + env['DRIVE_FOLDER_ID']):
                        return httpx.Response(200, json={
                            'id': env['DRIVE_FOLDER_ID'], 'mimeType': 'application/vnd.google-apps.folder',
                            'trashed': False})
                    if path.endswith('/files'):
                        query = request.url.params['q']
                        if query == "'" + env['DRIVE_FOLDER_ID'] + "' in parents and trashed=false":
                            files = [{'id': folder_id, 'name': 'C-1001',
                                      'mimeType': 'application/vnd.google-apps.folder'}]
                        else:
                            self.assertEqual(query, "'" + folder_id + "' in parents and trashed=false")
                            files = list(metadata.values())
                        return httpx.Response(200, json={'files': files})
                    file = metadata.get(path.rsplit('/', 1)[-1])
                    if file:
                        if request.url.params.get('alt') == 'media':
                            reads['drive_documents'] += 1
                            return httpx.Response(200, content=pdfs[file['name']])
                        return httpx.Response(200, json=file)
                elif request.url.host == 'gmail.googleapis.com':
                    if path.endswith('/profile'):
                        return httpx.Response(200, json={'emailAddress': 'demo@example.test'})
                    if path.endswith('/messages'):
                        self.assertEqual(request.url.params['q'], env['GMAIL_INTAKE_QUERY'])
                        return httpx.Response(200, json={'messages': [{'id': message_id}], 'resultSizeEstimate': 1})
                    if path.endswith('/messages/' + message_id):
                        return httpx.Response(200, json=message)
                    name = attachment_names.get(path.rsplit('/', 1)[-1])
                    if '/attachments/' in path and name:
                        reads['gmail_attachments'] += 1
                        return httpx.Response(200, json={
                            'size': len(pdfs[name]),
                            'data': base64.urlsafe_b64encode(pdfs[name]).decode().rstrip('=')})
                self.fail('Unexpected offline Google operation')

            attempts = []

            class CitedOfflineExtractor:
                version = 'offline-google-workflow-composition-v1'
                configuration_fingerprint = None
                usage = {'external_calls': 0, 'model_input_tokens': 0, 'model_output_tokens': 0}

                def extract(self, claim):
                    attempts.append(deepcopy(claim))
                    return claim

            state_path = root / 'arrival.sqlite'
            app = Application(state_path)
            app.configure_intake_session('live-demo', ['C-1001'])
            finance = AppUser('officer-1', 'demo.finance', 'Demo Finance Officer', 'finance')
            engineer = AppUser('engineer-1', 'demo.engineer', 'Demo AI Engineer', 'engineer')
            self.assertEqual(app.queue_view(finance)['claims'], [])

            with httpx.Client(transport=httpx.MockTransport(google_response), trust_env=False) as client:
                with GoogleSources(env, client=client) as sources:
                    worker = IntakeWorker(app, sources, references, CitedOfflineExtractor,
                                          expected_ids=['C-1001'])
                    self.assertTrue(worker.poll_once())
                    self.assertEqual(sources.errors, {})
                    self.assertEqual(reads, {'drive_documents': 4, 'gmail_attachments': 4})
                    self.assertEqual(len(attempts), 1)
                    self.assertTrue(attempts[0]['citations'])
                    for private in ('PRIVATE_GUEST_SENTINEL', 'SENSITIVE_PASSENGER_SENTINEL',
                                    'SENSITIVE_ETICKET_SENTINEL'):
                        self.assertNotIn(private, canonical(attempts))
                    states = {row['source']: row['state'] for row in worker.status()['submissions']}
                    self.assertEqual(states, {'drive': 'review', 'gmail': 'duplicate'})

                # New application, Google client state, and worker reuse only the
                # durable arrival ledger; neither delivery is extracted again.
                reopened = Application(state_path)
                with GoogleSources(env, client=client) as restarted_sources:
                    restarted = IntakeWorker(reopened, restarted_sources, References(references_path),
                                             CitedOfflineExtractor, expected_ids=['C-1001'])
                    self.assertTrue(restarted.poll_once())
                    self.assertEqual(len(attempts), 1)
                    self.assertEqual(reads, {'drive_documents': 4, 'gmail_attachments': 4})
                    queue = reopened.queue_view(finance)
                    self.assertEqual(len(queue['claims']), 1)
                    claim = queue['claims'][0]
                    self.assertEqual(claim['claim_id'], 'C-1001')
                    self.assertEqual(claim['input']['claimed_amount'], '820.00')
                    self.assertEqual(claim['calculation']['calculated_amount'], '820.00')
                    self.assertIsNone(claim['active_batch'])
                    with reopened._tx() as db:
                        self.assertEqual(db.execute('SELECT count(*) FROM h_revisions').fetchone()[0], 1)
                        self.assertEqual(db.execute('SELECT count(*) FROM h_batches').fetchone()[0], 0)
                        self.assertEqual(db.execute('SELECT count(*) FROM h_exports').fetchone()[0], 0)

                    prepared = reopened.prepare_review(finance, {
                        'run_id': claim['run_id'], 'claim_id': claim['claim_id'],
                        'expected_revision': claim['revision_token'], 'operation_key': 'composition-prepare'})
                    decision = {'batch_id': prepared['batch']['batch_id'],
                                'digest': prepared['batch']['digest'], 'decision': 'approve',
                                'consent': True, 'operation_key': 'composition-approve'}
                    with self.assertRaisesRegex(WorkflowError, '^CONSENT_REQUIRED$'):
                        reopened.review_decision(finance, {**decision, 'consent': False})
                    with self.assertRaisesRegex(WorkflowError, '^PERMISSION_DENIED$'):
                        reopened.review_decision(engineer, decision)
                    approved = reopened.review_decision(finance, decision)
                    self.assertEqual(approved['handoff'], 'Exported')
                    self.assertIsNone(approved['export_error'])
                    batch = approved['batch']
                    self.assertEqual(batch['approval']['actor_id'], finance.actor_id)
                    self.assertEqual(batch['approval']['snapshot_digest'], decision['digest'])
                    workbook = reopened.export_artifact(finance, batch['batch_id'], batch['digest'])
                    validation = validate_workbook(workbook, batch, batch['approval'], SYNTHETIC_TEMPLATE)
                    self.assertEqual(validation['member_ids'], ['C-1001'])
                    self.assertTrue(restarted.poll_once())
                    self.assertEqual(len(attempts), 1)
                    with reopened._tx() as db:
                        self.assertEqual(db.execute('SELECT count(*) FROM h_exports').fetchone()[0], 1)
                        self.assertEqual(db.execute('SELECT count(*) FROM h_revisions').fetchone()[0], 1)


if __name__ == '__main__':
    unittest.main()
