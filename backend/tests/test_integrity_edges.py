from datetime import date
import pytest
from app.models import User, HandlingTransaction, PhysicalMovement, Workslip, WorkslipTransactionLink
from .test_mandatory_cases import _create_op
from .test_audit_regressions import ready_field, transaction
from .test_financial_regressions import slip_payload


def test_reused_request_key_rejects_a_different_quantity(client, seeded_env, db_session):
    env = seeded_env
    ready_field(db_session, env)
    op = _create_op(client, env['field_headers'], env)
    txn = transaction(client, env, op, idempotency_key='synthetic-retry-key')
    response = client.post('/api/v1/operations/transactions', headers=env['field_headers'], json={
        'operation_id': op['id'], 'transaction_date': date.today().isoformat(), 'source_location': 'Test wagon',
        'destination_location': 'Test platform', 'activity_type_id': env['activities']['WAGON_UNLOADING'],
        'actual_bags': 999, 'record_physical_movement': True, 'idempotency_key': 'synthetic-retry-key'})
    assert response.status_code == 409
    assert db_session.get(HandlingTransaction, txn['id']).actual_bags == 1000
    assert db_session.query(PhysicalMovement).count() == 1


def test_last_active_administrator_cannot_be_disabled(client, seeded_env):
    admin = next(user for user in client.get('/api/v1/users', headers=seeded_env['admin_headers']).json() if user['username'] == 'admin')
    response = client.patch(f"/api/v1/users/{admin['id']}", headers=seeded_env['admin_headers'], json={'status': 'INACTIVE'})
    assert response.status_code == 409


def test_invalid_related_record_rolls_back_entire_operation(client, seeded_env, db_session):
    env = seeded_env
    ready_field(db_session, env)
    op = _create_op(client, env['field_headers'], env)
    response = client.post('/api/v1/operations/transactions', headers=env['field_headers'], json={
        'operation_id': op['id'], 'transaction_date': date.today().isoformat(), 'source_location': 'A', 'destination_location': 'B',
        'activity_type_id': env['activities']['WAGON_UNLOADING'], 'gang_id': 999999,
        'actual_bags': 100, 'record_physical_movement': True})
    assert response.status_code == 404
    assert db_session.query(HandlingTransaction).count() == 0
    assert db_session.query(PhysicalMovement).count() == 0


def test_draft_workslip_follows_authorized_source_correction(client, seeded_env, db_session):
    env = seeded_env
    ready_field(db_session, env)
    op = _create_op(client, env['field_headers'], env)
    txn = transaction(client, env, op)
    client.post(f"/api/v1/operations/transactions/{txn['id']}/verify", headers=env['admin_headers'], json={'action': 'VERIFIED'})
    slip = client.post('/api/v1/workslips/generate', headers=env['admin_headers'], json=slip_payload(env, op)).json()
    response = client.post(f"/api/v1/operations/transactions/{txn['id']}/authorize-correction", headers=env['admin_headers'],
        json={'actual_bags': 900, 'expected_version': 2, 'reason': 'Synthetic draft correction test'})
    assert response.status_code == 200, response.text
    refreshed = db_session.get(Workslip, slip['id'])
    assert refreshed.total_bags == 900
    assert str(refreshed.total_amount) == '2250.00'
    assert db_session.query(WorkslipTransactionLink).one().original_bags == 1000


@pytest.mark.parametrize('password', ['a' * 73, '🔒' * 20])
def test_bcrypt_length_limit_is_validated_without_server_errors(client, seeded_env, password):
    response = client.post('/api/v1/users', headers=seeded_env['admin_headers'], json={
        'username': 'test-password-limit', 'full_name': 'Synthetic password test', 'temporary_password': password})
    assert response.status_code == 422


def test_fractional_allocation_bags_are_rejected(client, seeded_env, db_session):
    env = seeded_env
    ready_field(db_session, env)
    op = _create_op(client, env['field_headers'], env)
    gang = client.post('/api/v1/labour/gangs', headers=env['field_headers'], json={
        'gang_code': 'TEST-DECIMAL', 'gang_name': 'Test decimal gang', 'contractor_id': env['contractor']['id']}).json()
    assignment = client.post('/api/v1/operations/allocations', headers=env['field_headers'], json={
        'operation_id': op['id'], 'gang_id': gang['id'], 'activity_type_id': env['activities']['WAGON_UNLOADING'], 'planned_bags': 10}).json()
    response = client.patch(f"/api/v1/operations/allocations/{assignment['created_assignment_ids'][0]}", headers=env['field_headers'], json={'actual_bags': 1.5})
    assert response.status_code == 422
