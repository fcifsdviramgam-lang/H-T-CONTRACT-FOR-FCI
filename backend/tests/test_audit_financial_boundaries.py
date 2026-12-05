"""Additional negative financial/access boundaries on the finalized application."""
from decimal import Decimal
import pytest
from app.models import ContractRate
from tests.test_complete_audit import approved_transactions, workslip


@pytest.mark.parametrize('unit,status', [('PER_TRIP', 400), ('PER_TRUCK', 400), ('PER_WAGON', 400), ('CUSTOM', 409)])
def test_unlinked_or_unconfigured_count_rates_do_not_create_charges(client, seeded_env, db_session, unit, status):
    op, _ = approved_transactions(client, seeded_env, db_session)
    rate = db_session.query(ContractRate).filter_by(contract_id=seeded_env['contract']['id'], activity_type_id=seeded_env['activities']['DIRECT_WAGON_TO_TRUCK']).one()
    rate.unit_of_measurement = unit
    db_session.commit()
    r = workslip(client, seeded_env, op)
    assert r.status_code == status, r.text
    # Production dependency cleanup rolls back failed requests; this fixture intentionally shares its session.
    db_session.rollback()
    from app.models import Workslip
    assert db_session.query(Workslip).count() == 0


def test_overlapping_rate_periods_are_rejected(client, seeded_env):
    r = client.post('/api/v1/contracts/rates', headers=seeded_env['admin_headers'], json={
        'contract_id': seeded_env['contract']['id'], 'activity_type_id': seeded_env['activities']['DIRECT_WAGON_TO_TRUCK'],
        'schedule_item_number': 'SYNTHETIC-OVERLAP', 'description': 'Overlapping synthetic rate',
        'unit_of_measurement': 'PER_BAG', 'base_rate': '2.50', 'effective_from': '2026-06-01',
    })
    assert r.status_code == 409


def test_field_user_cannot_read_other_contractor_fleet_or_contracts(client, seeded_env):
    ah, fh = seeded_env['admin_headers'], seeded_env['field_headers']
    depot = client.post('/api/v1/masters/depots', headers=ah, json={'code': 'OTHER-LOC', 'name': 'Other synthetic location'}).json()
    contractor = client.post('/api/v1/masters/contractors', headers=ah, json={'code': 'OTHER-CTR', 'name': 'Other synthetic contractor'}).json()
    contract = client.post('/api/v1/contracts', headers=ah, json={
        'contract_number': 'OTHER-SYNTHETIC-CONTRACT', 'contractor_id': contractor['id'], 'depot_id': depot['id'],
        'commencement_date': '2026-01-01', 'expiry_date': '2027-12-31',
    }).json()
    truck = client.post('/api/v1/trucks', headers=ah, json={'registration_number': 'OTHERSYN01', 'contractor_id': contractor['id']}).json()
    gang = client.post('/api/v1/labour/gangs', headers=ah, json={'gang_code': 'OTHER-GANG', 'gang_name': 'Other synthetic gang',
                       'contractor_id': contractor['id'], 'assigned_depot_id': depot['id']}).json()
    assert all(c['id'] != contract['id'] for c in client.get('/api/v1/contracts', headers=fh).json())
    assert all(t['id'] != truck['id'] for t in client.get('/api/v1/trucks', headers=fh).json())
    assert all(g['id'] != gang['id'] for g in client.get('/api/v1/labour/gangs', headers=fh).json())
    assert client.get(f"/api/v1/contracts/{contract['id']}/rates", headers=fh).status_code == 403
    assert client.post('/api/v1/trucks', headers=fh, json={'registration_number': 'FORGEDOTHER01', 'contractor_id': contractor['id']}).status_code == 403
