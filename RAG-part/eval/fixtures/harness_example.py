"""Small label-free fictional source pack shared by harness boundary tests."""
from poc.wayfarer_workflow.store import fingerprint


def trusted_pack_fixture():
    policy = {'version': 'example-v1',
              'daily_rates': {'AS': {'staff': '70.00', 'freelancer': '60.00'}},
              'midnight_amount': '60.00', 'large_group_amount': '100.00'}
    claims = []
    for suffix, days, claimed in [('A', 5, '350.00'), ('B', 6, '420.00')]:
        claim_id = 'C-TEST-' + suffix
        leader = 'TL-TEST-' + suffix
        documents = [('claim', 'Total claimed S$' + claimed),
                     ('manifest', 'Scheduled departure: 09:00'),
                     ('rooming', 'Total 19 guests'),
                     ('boarding', 'Outbound boarding evidence')]
        sections = [{'document': f'claims/{claim_id}/{kind}.pdf', 'page': 1,
                     'kind': kind, 'text': text} for kind, text in documents]
        citations = [
            {'field': field, 'document': section['document'], 'page': 1, 'quote': section['text']}
            for field, section in zip(('claimed_amount', 'scheduled_departure', 'rooming_guests'), sections)]
        citations.extend([
            {'field': 'days', 'document': 'tour_assignments.csv', 'page': None,
             'quote': f'{days}D4N Fictional tour {suffix}'},
            {'field': 'hr_status', 'document': 'hr_tour_leaders.csv', 'page': None,
             'quote': f'{leader},staff'}])
        claim = {'claim_id': claim_id, 'tour_code': 'AS-TEST-' + suffix,
                 'tour_leader_id': leader, 'days': days, 'region': 'AS', 'hr_status': 'staff',
                 'scheduled_departure': '09:00', 'rooming_guests': 19,
                 'claimed_amount': claimed, 'ops_status': None, 'ops_daily_rate': None,
                 'ops_total': None, 'replaces_claim_id': None, 'issues': [],
                 'citations': citations, 'sections': sections}
        claim['input_fingerprint'] = fingerprint(claim)
        claims.append(claim)
    return {'metadata': {'classification': 'fictional_benchmark', 'labels_loaded': False,
                         'source_sha256': fingerprint({'policy': policy, 'claims': claims}),
                         'projection_version': 'safe-pack-v1'},
            'policy': policy, 'claims': claims}
