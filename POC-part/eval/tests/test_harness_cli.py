"""Startup and repeat initialization through the actual command-line boundary."""
import json
import socket
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from eval.tests.test_workflow_pack import fixture_files, write_pack
from poc.wayfarer_workflow.harness import FinanceHarness
from poc.wayfarer_workflow.identity import DemoSessions
from poc.wayfarer_workflow.pack import load_pack
from poc.wayfarer_workflow.runner import build_batch


class HarnessCLITests(unittest.TestCase):
    def test_occupied_dashboard_port_explains_how_to_open_or_restart(self):
        with tempfile.TemporaryDirectory() as directory, socket.socket() as occupied:
            state = Path(directory) / 'harness.sqlite'
            FinanceHarness(state)
            occupied.bind(('127.0.0.1', 0))
            occupied.listen()
            port = occupied.getsockname()[1]
            result = subprocess.run([sys.executable, '-m', 'poc.wayfarer_workflow', 'harness-serve',
                                     '--state', str(state), '--port', str(port)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            report = json.loads(result.stderr)
            self.assertEqual(report['error'], 'PORT_IN_USE')
            self.assertIn(str(port), report['help'])
            self.assertEqual(report['url'], 'http://127.0.0.1:' + str(port))

    def test_init_reads_pack_and_keeps_the_financial_batch_unapproved(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pack = root / 'harness.zip'
            write_pack(pack, fixture_files(), outer=True)
            state = root / 'harness.sqlite'
            result = subprocess.run([sys.executable, '-m', 'poc.wayfarer_workflow', 'harness-init',
                                     '--data-pack', str(pack), '--state', str(state)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report['claim_count'], 1)
            sessions = DemoSessions()
            finance = sessions.resolve(sessions.create('finance'))
            queue = FinanceHarness(state).queue(finance)
            self.assertEqual(queue['claims'][0]['calculation']['calculated_amount'], '820.00')
            self.assertEqual(queue['batches'], [])

    def test_saved_predictions_are_validated_and_repeat_init_has_one_import(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pack = root / 'pack.zip'
            write_pack(pack, fixture_files())
            predictions = root / 'predictions.json'
            predictions.write_text(json.dumps(build_batch(load_pack(pack))))
            state = root / 'harness.sqlite'
            command = [sys.executable, '-m', 'poc.wayfarer_workflow', 'harness-init', '--data-pack', str(pack),
                       '--predictions', str(predictions), '--state', str(state)]
            for _ in range(2):
                result = subprocess.run(command, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
            sessions = DemoSessions()
            finance = sessions.resolve(sessions.create('finance'))
            self.assertEqual(len(FinanceHarness(state).audit(finance)), 1)
            data = json.loads(predictions.read_text())
            data['approved'] = 'PRIVATE UNSUPPORTED FLAG'
            predictions.write_text(json.dumps(data))
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn('PRIVATE UNSUPPORTED FLAG', result.stderr + result.stdout)


if __name__ == '__main__':
    unittest.main()
