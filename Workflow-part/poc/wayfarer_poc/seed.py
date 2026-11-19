"""Fictional, label-free source custody for the integrated local demonstration."""
from decimal import Decimal
from poc.wayfarer_workflow.store import fingerprint


def fictional_pack(count=400):
    if type(count) is not int or not 3 <= count <= 1000:
        raise ValueError('INVALID_DEMO_COUNT')
    policy = {'version': 'fictional-policy-v1', 'daily_rates': {
        'AS': {'staff': '80.00', 'freelancer': '70.00'},
        'AU': {'staff': '90.00', 'freelancer': '80.00'},
        'EU': {'staff': '95.00', 'freelancer': '85.00'}},
        'midnight_amount': '60.00', 'large_group_amount': '100.00'}
    claims = []
    for index in range(1, count + 1):
        cid, leader = f'C-DEMO-{index:04d}', f'TL-DEMO-{index:04d}'
        region = 'EU' if index == 3 or index % 7 == 0 else 'AS'
        status = 'freelancer' if index == 2 or index % 4 == 0 else 'staff'
        days = 6 if index == 1 else 5 if index == 2 else 8 if index == 3 else 4 + index % 7
        tour = f'{region}-DEMO-{index:04d}'
        replaces = None
        if index == 21:
            previous = claims[-1]
            tour, leader, region, status, days = (previous[k] for k in ('tour_code','tour_leader_id','region','hr_status','days'))
        if index == 31:
            previous = claims[-1]
            tour, leader, region, status, days = (previous[k] for k in ('tour_code','tour_leader_id','region','hr_status','days'))
            replaces = previous['claim_id']
        departure, guests = ('04:30' if index % 9 == 0 else '09:00'), 35 if index % 11 == 0 else 23
        amount = Decimal(policy['daily_rates'][region][status]) * days
        amount += Decimal('60') if departure == '04:30' else 0
        amount += Decimal('100') if guests >= 31 else 0
        claimed = format(amount + (Decimal('20') if index == 2 or index % 6 == 0 else 0), '.2f')
        if index == 2:
            claimed = '350.00'
        missing_rooming = index == 3 or index % 17 == 0
        sections = [
            {'document': f'claims/{cid}/claim.pdf', 'page': 1, 'kind': 'claim',
             'text': f'Fictional claim {cid}\nTour {tour}\nTotal claimed S${claimed}'},
            {'document': f'claims/{cid}/manifest.pdf', 'page': 1, 'kind': 'manifest',
             'text': f'Scheduled departure: {departure}\nFictional outbound flight evidence'},
            {'document': f'claims/{cid}/boarding.pdf', 'page': 1, 'kind': 'boarding',
             'text': 'Fictional outbound boarding evidence. Identity fields omitted from this projection.'}]
        if not missing_rooming:
            sections.append({'document': f'claims/{cid}/rooming.pdf', 'page': 1, 'kind': 'rooming',
                             'text': f'Total {guests} guests excluding the tour leader'})
        citations = [{'field': field, 'document': section['document'], 'page': 1, 'quote': section['text']}
                     for field, section in [('claimed_amount', sections[0]), ('scheduled_departure', sections[1])]]
        if not missing_rooming:
            citations.append({'field': 'rooming_guests', 'document': sections[-1]['document'],
                              'page': 1, 'quote': sections[-1]['text']})
        citations.extend([
            {'field': 'days', 'document': 'tour_assignments.csv', 'page': None, 'quote': f'{days}D Fictional assignment {cid}'},
            {'field': 'hr_status', 'document': 'hr_tour_leaders.csv', 'page': None, 'quote': f'{leader},{status}'}])
        claim = {'claim_id': cid, 'tour_code': tour, 'tour_leader_id': leader,
                 'days': days, 'region': region, 'hr_status': status, 'scheduled_departure': departure,
                 'rooming_guests': None if missing_rooming else guests, 'claimed_amount': claimed,
                 'ops_status': None, 'ops_daily_rate': None, 'ops_total': None,
                 'replaces_claim_id': replaces, 'issues': ['MISSING_ROOMING_TOTAL'] if missing_rooming else [],
                 'citations': citations, 'sections': sections}
        if index == 25:
            claim['ops_total'] = '500.00'
            ops = {'document': f'claims/{cid}/ops.pdf', 'page': 1, 'kind': 'ops', 'text': 'Ops amended total: S$500.00'}
            sections.append(ops)
            citations.append({'field': 'ops_total', 'document': ops['document'], 'page': 1, 'quote': ops['text']})
        claim['input_fingerprint'] = fingerprint(claim)
        claims.append(claim)
    return {'metadata': {'classification': 'fictional_benchmark', 'labels_loaded': False,
                         'source_sha256': fingerprint({'policy': policy, 'claims': claims}),
                         'projection_version': 'fictional-source-passages-v1'}, 'policy': policy, 'claims': claims}
