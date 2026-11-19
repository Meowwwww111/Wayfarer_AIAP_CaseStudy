"""Consolidated report of verified, existing approvals (no payment transition)."""
from decimal import Decimal
from io import BytesIO
import zipfile

from poc.wayfarer_workflow.exports import _package_parts, _sheet, _read_sheet
from poc.wayfarer_workflow.store import WorkflowError


def build_reviewed_workbook(records):
    def strings(values):
        return [('inlineStr', str(value)) for value in values]

    claims = [strings(('claim_id', 'tour_code', 'claimed_sgd', 'approved_sgd'))]
    approvals = [strings(('claim_id', 'run_id', 'revision', 'batch_id', 'snapshot_digest',
                          'approver_id', 'approver_name', 'approved_at_utc'))]
    total = Decimal('0.00')
    for batch, member in records:
        approval = batch['approval']
        claims.append(strings((member['claim_id'], member['tour_code'])) + [
            ('n', member['claimed_amount']), ('n', member['calculated_amount'])])
        total += Decimal(member['calculated_amount'])
        approvals.append(strings((member['claim_id'], batch['run_id'], member['revision'],
            batch['batch_id'], batch['digest'], approval['actor_id'], approval['display_name'], approval['approved_at'])))
    totals = [strings(('currency', 'approved_total')), [('inlineStr', 'SGD'), ('n', format(total, '.2f'))],
              strings(('Report', 'Existing approvals; download does not confirm payment'))]
    sheets = (claims, totals, approvals)
    parts = _package_parts(('Claims', 'Totals', 'Approvals'))
    for number, rows in enumerate(sheets, 1):
        parts[f'xl/worksheets/sheet{number}.xml'] = _sheet(rows)
    output = BytesIO()
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as book:
        for name, data in sorted(parts.items()):
            entry = zipfile.ZipInfo(name, date_time=(2000, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            book.writestr(entry, data)
    data = output.getvalue()
    with zipfile.ZipFile(BytesIO(data)) as book:
        for number, expected in enumerate(sheets, 1):
            if _read_sheet(book.read(f'xl/worksheets/sheet{number}.xml')) != expected:
                raise WorkflowError('EXPORT_INTEGRITY')
    return data
