"""Durable operation-key binding and explicit uncertain outcomes."""
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
from threading import Barrier
import unittest

from poc.wayfarer_workflow.operations import (
    initialize_operations, reserve_operation, finish_operation, get_operation,
)
from poc.wayfarer_workflow.store import WorkflowError


class HarnessOperationTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        initialize_operations(self.db)

    def tearDown(self):
        self.db.close()

    def reserve(self, **patch):
        values = dict(key='op-1', kind='approve', actor_id='demo-finance',
                      scope={'run_id': 'run-a', 'claim_ids': ['C-A']},
                      request={'digest': 'a' * 64, 'consent': True})
        values.update(patch)
        return reserve_operation(self.db, **values)

    def test_identical_retry_returns_the_recorded_result_after_completion(self):
        self.assertEqual(self.reserve()['status'], 'InProgress')
        result = {'decision_id': 'decision-1', 'status': 'Approved'}
        finish_operation(self.db, 'op-1', result)
        repeated = self.reserve()
        self.assertFalse(repeated['new'])
        self.assertEqual(repeated['result'], result)
        self.assertEqual(repeated['status'], 'Complete')

    def test_same_key_with_changed_type_actor_scope_or_payload_is_rejected(self):
        self.reserve()
        alternatives = [dict(kind='export'), dict(actor_id='demo-reviewer'),
                        dict(scope={'run_id': 'run-b', 'claim_ids': ['C-A']}),
                        dict(request={'digest': 'b' * 64, 'consent': True})]
        for patch in alternatives:
            with self.subTest(patch=patch), self.assertRaisesRegex(WorkflowError, 'OPERATION_CONFLICT'):
                self.reserve(**patch)

    def test_in_progress_and_unknown_outcomes_never_reserve_a_new_effect(self):
        self.assertTrue(self.reserve()['new'])
        self.assertFalse(self.reserve()['new'])
        finish_operation(self.db, 'op-1', {'reason_code': 'RECONCILE_REQUIRED'}, 'OutcomeUnknown')
        retry = self.reserve()
        self.assertFalse(retry['new'])
        self.assertEqual(retry['status'], 'OutcomeUnknown')

    def test_canonical_dictionary_order_does_not_change_the_request_binding(self):
        self.reserve()
        repeated = self.reserve(scope={'claim_ids': ['C-A'], 'run_id': 'run-a'},
                                request={'consent': True, 'digest': 'a' * 64})
        self.assertFalse(repeated['new'])
        for number, scope in enumerate(('run-only', ['run-a', 'C-A'])):
            self.assertTrue(self.reserve(key=f'scope-{number}', scope=scope)['new'])

    def test_operation_records_survive_restart_and_reservations_use_caller_transactions(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'ledger.sqlite'
            first = sqlite3.connect(path)
            initialize_operations(first)
            first.execute('BEGIN IMMEDIATE')
            reserve_operation(first, 'persisted', 'export', 'finance', 'run-a', {'batch_id': 'batch-a'})
            first.commit()
            first.execute('BEGIN IMMEDIATE')
            reserve_operation(first, 'rolled-back', 'export', 'finance', 'run-a', {})
            first.rollback()
            first.close()
            second = sqlite3.connect(path)
            try:
                self.assertEqual(get_operation(second, 'persisted')['status'], 'InProgress')
                with self.assertRaisesRegex(WorkflowError, 'OPERATION_NOT_FOUND'):
                    get_operation(second, 'rolled-back')
            finally:
                second.close()

    def test_completed_outcome_cannot_be_replaced(self):
        self.reserve()
        finish_operation(self.db, 'op-1', {'export_id': 'export-a'})
        with self.assertRaisesRegex(WorkflowError, 'OPERATION_CONFLICT'):
            finish_operation(self.db, 'op-1', {'export_id': 'export-b'})
        self.assertEqual(get_operation(self.db, 'op-1')['result'], {'export_id': 'export-a'})

    def test_concurrent_identical_requests_have_one_durable_outcome(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'concurrent.sqlite'
            setup = sqlite3.connect(path)
            try:
                initialize_operations(setup)
            finally:
                setup.close()
            start = Barrier(2)
            def attempt():
                connection = sqlite3.connect(path, timeout=5)
                try:
                    start.wait(timeout=5)
                    connection.execute('BEGIN IMMEDIATE')
                    operation = reserve_operation(connection, 'same-key', 'export', 'finance', 'run-a', {'batch': 'batch-a'})
                    if operation['new']:
                        finish_operation(connection, 'same-key', {'export_id': 'one-export'})
                    connection.commit()
                    return operation['new'], get_operation(connection, 'same-key')['result']
                finally:
                    connection.close()
            with ThreadPoolExecutor(max_workers=2) as executor:
                outcomes = list(executor.map(lambda _: attempt(), range(2)))
            self.assertEqual(sorted(new for new, _ in outcomes), [False, True])
            self.assertEqual([result for _, result in outcomes], [{'export_id': 'one-export'}] * 2)

    def test_invalid_or_missing_operations_use_safe_codes(self):
        for patch in (dict(key=''), dict(kind=None), dict(actor_id=[]), dict(request={'value': float('nan')})):
            with self.subTest(patch=patch), self.assertRaisesRegex(WorkflowError, 'INVALID_OPERATION'):
                self.reserve(**patch)
        with self.assertRaisesRegex(WorkflowError, 'OPERATION_NOT_FOUND'):
            finish_operation(self.db, 'absent', {})
        self.reserve()
        with self.assertRaisesRegex(WorkflowError, 'INVALID_OPERATION_STATUS'):
            finish_operation(self.db, 'op-1', {}, 'Paid')
