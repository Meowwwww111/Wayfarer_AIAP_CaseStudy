"""Server-owned demonstration identity and claim-scope enforcement."""
from dataclasses import FrozenInstanceError
import unittest

from poc.wayfarer_workflow.identity import Principal, DemoSessions, authorize
from poc.wayfarer_workflow.store import WorkflowError


class HarnessIdentityTests(unittest.TestCase):
    def test_mock_profiles_grant_only_their_server_owned_permissions(self):
        sessions = DemoSessions()
        finance = sessions.resolve(sessions.create('finance'))
        self.assertEqual(authorize(finance, 'approve'), finance)
        for profile in ('reviewer', 'auditor', 'processor'):
            principal = sessions.resolve(sessions.create(profile))
            with self.subTest(profile=profile), self.assertRaisesRegex(WorkflowError, 'PERMISSION_DENIED'):
                authorize(principal, 'approve')
        self.assertFalse(sessions.resolve(sessions.create('processor')).is_human)

    def test_processor_cannot_gain_personal_consent_even_with_approval_permission(self):
        model = Principal('model', 'Demo processor', {'approve', 'return', 'reject'}, is_human=False)
        for action in ('approve', 'return', 'reject'):
            with self.subTest(action=action), self.assertRaisesRegex(WorkflowError, 'HUMAN_ACTION_REQUIRED'):
                authorize(model, action)

    def test_scoped_principal_cannot_cross_run_or_claim_boundaries(self):
        reviewer = Principal('reviewer-1', 'Demo reviewer', {'read', 'correct'}, {'run-a'}, {'C-A', 'C-B'})
        authorize(reviewer, 'correct', 'run-a', ('C-A', 'C-B'))
        for run_id, claim_ids in [('run-b', ('C-A',)), ('run-a', ('C-C',))]:
            with self.subTest(run_id=run_id, claim_ids=claim_ids), self.assertRaisesRegex(WorkflowError, 'SCOPE_DENIED'):
                authorize(reviewer, 'correct', run_id, claim_ids)

    def test_principal_permissions_and_scopes_cannot_be_mutated_after_construction(self):
        roles, runs = {'read'}, {'run-a'}
        principal = Principal('auditor-1', 'Demo auditor', roles, runs)
        roles.add('approve')
        runs.add('run-b')
        with self.assertRaises(FrozenInstanceError):
            principal.actor_id = 'finance'
        with self.assertRaisesRegex(WorkflowError, 'PERMISSION_DENIED'):
            authorize(principal, 'approve')
        with self.assertRaisesRegex(WorkflowError, 'SCOPE_DENIED'):
            authorize(principal, 'read', 'run-b')

    def test_sessions_are_opaque_revocable_and_do_not_accept_client_roles(self):
        sessions = DemoSessions()
        first, second = sessions.create('finance'), sessions.create('finance')
        self.assertNotEqual(first, second)
        self.assertNotIn('finance', first)
        sessions.revoke(first)
        with self.assertRaisesRegex(WorkflowError, 'AUTHENTICATION_REQUIRED'):
            sessions.resolve(first)
        authorize(sessions.resolve(second), 'approve')
        for profile in ('unknown', {'profile_id': 'finance', 'roles': ['approve']}):
            with self.subTest(profile=profile), self.assertRaisesRegex(WorkflowError, 'INVALID_PROFILE'):
                sessions.create(profile)

    def test_missing_session_and_unknown_action_fail_closed(self):
        sessions = DemoSessions()
        for token in (None, '', 'made-up', []):
            with self.subTest(token=token), self.assertRaisesRegex(WorkflowError, 'AUTHENTICATION_REQUIRED'):
                sessions.resolve(token)
        with self.assertRaisesRegex(WorkflowError, 'AUTHENTICATION_REQUIRED'):
            authorize(None, 'read')
        finance = sessions.resolve(sessions.create('finance'))
        with self.assertRaisesRegex(WorkflowError, 'PERMISSION_DENIED'):
            authorize(finance, 'pay')

    def test_profile_projection_labels_mock_identity_and_cannot_modify_the_registry(self):
        sessions = DemoSessions()
        profiles = sessions.profiles()
        self.assertEqual({p['profile_id'] for p in profiles}, {'finance', 'reviewer', 'auditor', 'processor'})
        self.assertTrue(all('demo' in p['identity_mode'].lower() for p in profiles))
        profiles[0]['roles'].append('pay')
        finance = sessions.resolve(sessions.create('finance'))
        with self.assertRaisesRegex(WorkflowError, 'PERMISSION_DENIED'):
            authorize(finance, 'pay')
