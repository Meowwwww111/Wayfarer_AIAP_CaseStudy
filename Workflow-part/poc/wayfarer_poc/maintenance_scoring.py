"""Exact, source-referenced training measurements; no inference or I/O."""
from copy import deepcopy

from poc.wayfarer_workflow.runner import MODEL_FIELDS


def score_training(bundle, batch):
    labels = bundle['labels']
    inputs, calculations = {}, {}
    duplicate = set()
    for name, target in (('inputs', inputs), ('claims', calculations)):
        for row in batch.get(name, []):
            claim_id = row.get('claim_id')
            if claim_id in target:
                duplicate.add(claim_id)
            target[claim_id] = row
    expected_facts = emitted_facts = correct_facts = correct_amounts = failed = 0
    unknown_total = unknown_correct = 0
    cases = []
    for claim_id in bundle['train_ids']:
        truth = labels[claim_id]
        observed, calculation = inputs.get(claim_id, {}), calculations.get(claim_id, {})
        amount = calculation.get('calculated_amount')
        valid = claim_id not in duplicate and calculation.get('status') in ('ReviewReady', 'Superseded')
        correct = valid and amount == truth['amount']
        correct_amounts += correct
        failed += not valid
        for field in MODEL_FIELDS:
            expected, actual = truth['fields'][field], observed.get(field)
            if expected is None:
                unknown_total += 1
                unknown_correct += field in observed and actual is None
            else:
                expected_facts += 1
            if actual is not None:
                emitted_facts += 1
                correct_facts += (claim_id not in duplicate and expected is not None
                                  and type(actual) is type(expected) and actual == expected)
        cases.append({'claim_id': claim_id, 'expected_amount': truth['amount'],
                      'calculated_amount': amount, 'correct_amount': bool(correct),
                      'status': calculation.get('status', 'ExecutionFailed'),
                      'reasons': calculation.get('reasons', []),
                      'input': deepcopy(observed)})
    precision = correct_facts / emitted_facts if emitted_facts else None
    recall = correct_facts / expected_facts if expected_facts else None
    extra = set(inputs) - set(bundle['train_ids']) | set(calculations) - set(bundle['train_ids'])
    metrics = {'total_cases': len(bundle['train_ids']), 'correct_amounts': correct_amounts,
               'amount_accuracy': correct_amounts / len(bundle['train_ids']), 'failed_cases': failed,
               'correct_fields': correct_facts, 'expected_fields': expected_facts,
               'emitted_fields': emitted_facts, 'field_precision': precision, 'field_recall': recall,
               'unknown_fields_total': unknown_total, 'unknown_fields_correct': unknown_correct,
               'extra_cases': len(extra), 'duplicate_cases': len(duplicate)}
    passed = (metrics['amount_accuracy'] >= .99 and precision is not None and precision >= .99
              and recall is not None and recall >= .99 and not extra and not duplicate and failed == 0)
    return {'metrics': metrics, 'cases': cases, 'passed': passed}
