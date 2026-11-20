"""Disposable payment UI fixture with one confirmed overpayment; no real accounts."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from eval.tests.test_settlements import SettlementTests
from poc.wayfarer_poc.auth import LocalAccounts
from poc.wayfarer_poc.http import POCServer

fixture = SettlementTests()
fixture.setUp()
fixture.arrive('1000.00')
instruction = fixture.approve()['instruction_ids'][0]
fixture.confirm(instruction, 'PAYMENT', '1000.00')
fixture.arrive('900.00')
if '--review-queue' in sys.argv:
    fixture.arrive('500.00', replace=False, tour_code='AS-JPN-2611-B')
accounts = LocalAccounts(fixture.app.path)
token = accounts.ensure_bootstrap().read_text().strip()
accounts.setup(token,
    {'username': 'finance.demo', 'display_name': 'Demo Finance', 'password': 'fictional-finance-password'},
    {'username': 'engineer.demo', 'display_name': 'Demo Engineer', 'password': 'fictional-engineer-password'})
server = POCServer(('127.0.0.1', 0), fixture.app, accounts, ROOT / 'poc/output/poc-web', demo_login=True)
print(json.dumps({'port': server.server_port}), flush=True)
try:
    server.serve_forever()
finally:
    server.server_close(); fixture.tmp.cleanup()
