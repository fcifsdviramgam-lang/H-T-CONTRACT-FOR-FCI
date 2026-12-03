"""All rates and payment records in this file are synthetic test data."""
from datetime import date
from decimal import Decimal
import pytest
from app.services.billing import compute_effective_rate, calculate_line_amount
from .test_mandatory_cases import _create_op
from .test_audit_regressions import ready_field, transaction


def slip_payload(env, op):
    return {"workslip_date": date.today().isoformat(), "contractor_id": env["contractor"]["id"],
        "contract_id": env["contract"]["id"], "depot_id": env["depot"]["id"], "operation_id": op["id"]}


def approved_slip(client, env, db):
    ready_field(db, env)
    op = _create_op(client, env["field_headers"], env)
    txn = transaction(client, env, op)
    assert client.post(f"/api/v1/operations/transactions/{txn['id']}/verify", headers=env["admin_headers"], json={"action": "VERIFIED"}).status_code == 200
    response = client.post('/api/v1/workslips/generate', headers=env['admin_headers'], json=slip_payload(env, op))
    assert response.status_code == 201, response.text
    slip = response.json()
    assert client.post(f"/api/v1/workslips/{slip['id']}/status", headers=env["admin_headers"], json={"status": "APPROVED"}).status_code == 200
    return op, txn, slip


def make_bill(client, env, slip, **overrides):
    payload = {"bill_date": date.today().isoformat(), "contractor_id": env["contractor"]["id"],
        "contract_id": env["contract"]["id"], "depot_id": env["depot"]["id"],
        "billing_period_from": date.today().isoformat(), "billing_period_to": date.today().isoformat(), "workslip_ids": [slip["id"]]}
    payload.update(overrides)
    return client.post('/api/v1/bills/generate', headers=env['admin_headers'], json=payload)


@pytest.mark.parametrize("mode,percentage,expected", [("SOR_PERCENT", "25", "125"), ("SOR_PERCENT", "-25", "75"), ("SOR_OF_PERCENT", "25", "25")])
def test_percentage_modes_are_distinct(mode, percentage, expected):
    assert compute_effective_rate(Decimal('100'), mode, Decimal(percentage)) == Decimal(expected)


@pytest.mark.parametrize('unit,quantity', [('PER_100_BAGS', '10'), ('PER_1000_BAGS', '1')])
def test_reported_billing_units_match_the_amount(unit, quantity):
    qty, amount = calculate_line_amount(unit_of_measurement=unit, bags=1000, weight_mt=Decimal('50'), rate=Decimal('125'))
    assert qty == Decimal(quantity)
    assert amount == qty * Decimal('125')


def test_distance_rates_preserve_each_movement_distance(client, seeded_env, db_session):
    env = seeded_env
    ready_field(db_session, env)
    aid = env['activities']['TRANSPORTATION']
    rate = client.post('/api/v1/contracts/rates', headers=env['admin_headers'], json={
        'contract_id': env['contract']['id'], 'activity_type_id': aid, 'schedule_item_number': 'TEST-DIST',
        'description': 'Synthetic distance test', 'unit_of_measurement': 'PER_MT_KM', 'base_rate': '1', 'effective_from': '2026-01-01'})
    assert rate.status_code == 201
    op = _create_op(client, env['field_headers'], env, expected_bags=3000)
    for bags, distance in [(1000, '5'), (2000, '10')]:
        txn = transaction(client, env, op, actual_bags=bags, distance_km=distance, activity_type_id=aid, record_physical_movement=False)
        client.post(f"/api/v1/operations/transactions/{txn['id']}/verify", headers=env['admin_headers'], json={'action': 'VERIFIED'})
    response = client.post('/api/v1/workslips/generate', headers=env['admin_headers'], json=slip_payload(env, op))
    assert response.status_code == 201, response.text
    assert Decimal(response.json()['total_amount']) == Decimal('1250')  # 50 MT * 5 km + 100 MT * 10 km
    assert sum(Decimal(item['quantity']) for item in response.json()['items'])==Decimal('1250')


def test_bill_cannot_claim_a_different_depot(client, seeded_env, db_session):
    env = seeded_env
    _, _, slip = approved_slip(client, env, db_session)
    other = client.post('/api/v1/masters/depots', headers=env['admin_headers'], json={'code': 'TEST-OTHER', 'name': 'Other test depot'}).json()
    assert make_bill(client, env, slip, depot_id=other['id']).status_code == 400


def test_paid_bill_cannot_be_cancelled_and_rebilled(client, seeded_env, db_session):
    env = seeded_env
    _, _, slip = approved_slip(client, env, db_session)
    bill = make_bill(client, env, slip).json()
    client.post(f"/api/v1/bills/{bill['id']}/status", headers=env['admin_headers'], json={'status': 'APPROVED'})
    payment = client.post(f"/api/v1/bills/{bill['id']}/payments", headers=env['admin_headers'], json={
        'payment_date': date.today().isoformat(), 'amount': '1', 'payment_reference': 'SYNTHETIC-ONLY'})
    assert payment.status_code == 201
    assert client.post(f"/api/v1/bills/{bill['id']}/status", headers=env['admin_headers'], json={'status': 'CANCELLED', 'reason': 'Synthetic test'}).status_code == 409


def test_payment_status_cannot_be_set_without_a_payment(client, seeded_env, db_session):
    env = seeded_env
    _, _, slip = approved_slip(client, env, db_session)
    bill = make_bill(client, env, slip).json()
    assert client.post(f"/api/v1/bills/{bill['id']}/status", headers=env['admin_headers'], json={'status': 'PAID'}).status_code == 400


def test_cancelled_workslip_cannot_be_reopened_with_released_links(client, seeded_env, db_session):
    env = seeded_env
    _, _, slip = approved_slip(client, env, db_session)
    cancelled = client.post(f"/api/v1/workslips/{slip['id']}/status", headers=env['admin_headers'], json={'status': 'CANCELLED', 'reason': 'Synthetic test cancellation'})
    assert cancelled.status_code == 200
    reopened = client.post(f"/api/v1/workslips/{slip['id']}/status", headers=env['admin_headers'], json={'status': 'APPROVED', 'reason': 'Unsafe revival test'})
    assert reopened.status_code == 409


def test_approved_workslip_source_weight_cannot_change(client, seeded_env, db_session):
    env = seeded_env
    _, txn, _ = approved_slip(client, env, db_session)
    response = client.post(f"/api/v1/operations/transactions/{txn['id']}/authorize-correction", headers=env['admin_headers'],
        json={'actual_bags': 1000, 'expected_version': 2, 'weight_mt': '60', 'reason': 'Synthetic weight correction test'})
    assert response.status_code == 409
