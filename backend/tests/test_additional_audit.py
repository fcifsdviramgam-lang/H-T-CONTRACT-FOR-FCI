from datetime import date
from decimal import Decimal
import pytest
from pydantic import ValidationError
from app.models import AuditLog, PhysicalMovement
from .test_mandatory_cases import _create_op
from .test_audit_regressions import ready_field, transaction
from .test_financial_regressions import slip_payload


def test_composite_claims_cannot_be_split_across_workslips(client, seeded_env, db_session):
    env = seeded_env
    ready_field(db_session, env)
    op = _create_op(client, env['field_headers'], env)
    component = transaction(client, env, op, activity_type_id=env['activities']['WAGON_UNLOADING'])
    composite = transaction(client, env, op, activity_type_id=env['activities']['DIRECT_WAGON_TO_TRUCK'], record_physical_movement=False)
    for txn in [component, composite]:
        assert client.post(f"/api/v1/operations/transactions/{txn['id']}/verify", headers=env['admin_headers'], json={'action': 'VERIFIED'}).status_code == 200
    payload = slip_payload(env, op)
    payload['transaction_ids'] = [component['id']]
    assert client.post('/api/v1/workslips/generate', headers=env['admin_headers'], json=payload).status_code == 201
    payload['transaction_ids'] = [composite['id']]
    assert client.post('/api/v1/workslips/generate', headers=env['admin_headers'], json=payload).status_code == 409


def test_gang_productivity_uses_elapsed_time_without_duplicate_hours(client, seeded_env, db_session):
    env = seeded_env
    ready_field(db_session, env)
    op = _create_op(client, env['field_headers'], env)
    gang = client.post('/api/v1/labour/gangs', headers=env['field_headers'], json={
        'gang_code': 'QA-HOURS', 'gang_name': 'Synthetic overlap test', 'contractor_id': env['contractor']['id']}).json()
    for start, end in [('08:00:00', '10:00:00'), ('09:00:00', '11:00:00')]:
        transaction(client, env, op, gang_id=gang['id'], start_time=f'{date.today()}T{start}', end_time=f'{date.today()}T{end}')
    result = client.get('/api/v1/labour/productivity', headers=env['field_headers']).json()[0]
    assert Decimal(result['total_working_hours']) == Decimal('3')
    assert result['total_bags_handled'] == 2000


def test_master_changes_are_audited_and_attendance_status_is_validated(client, seeded_env, db_session):
    actions = {r.action for r in db_session.query(AuditLog).all()}
    assert {'GODOWN_CREATED', 'COMMODITY_CREATED', 'CONTRACTOR_CREATED'} <= actions
    response = client.post('/api/v1/labour/attendance/bulk', headers=seeded_env['field_headers'], json={
        'attendance_date': date.today().isoformat(), 'gang_id': 12345, 'status': 'UNKNOWN'})
    assert response.status_code == 422


def test_42_wagon_rake_reconciles_partial_quantity_and_administrative_completion(client, seeded_env, db_session):
    env = seeded_env
    ready_field(db_session, env)
    op = _create_op(client, env['field_headers'], env, expected_bags=42000, rake='SYNTHETIC-42-WAGON')
    for i in range(42):
        response = client.post('/api/v1/operations/wagons', headers=env['field_headers'], json={
            'operation_id':op['id'],'wagon_number':f'QA42-{i:02d}', 'commodity_id':env['commodity']['id'],'expected_bags':1000})
        assert response.status_code == 201
        transaction(client, env, op, wagon_id=response.json()['id'], actual_bags=500 if i==41 else 1000)
    detail=client.get(f"/api/v1/operations/{op['id']}", headers=env['field_headers']).json()
    assert detail['reconciliation']['physical_bags']==41500
    assert detail['reconciliation']['pending_physical_bags']==500
    wagons=client.get(f"/api/v1/operations/{op['id']}/wagons", headers=env['field_headers']).json()
    assert len(wagons)==42
    assert sum(w['actual_bags'] for w in wagons)==41500
    assert sum(w['balance_bags'] for w in wagons)==500
    result=client.post(f"/api/v1/operations/{op['id']}/workflow",headers=env['admin_headers'],json={'action':'VERIFIED','remarks':'Synthetic shortage review only'})
    assert result.status_code==200
    detail=client.get(f"/api/v1/operations/{op['id']}",headers=env['admin_headers']).json()
    assert detail['rakes'][0]['status']=='COMPLETED'
    assert detail['reconciliation']['physical_bags']==41500  # approval never invents the missing 500 bags


def test_legacy_unlinked_physical_event_cannot_be_silently_corrected(client, seeded_env, db_session):
    env=seeded_env
    ready_field(db_session,env)
    op=_create_op(client,env['field_headers'],env)
    txn=transaction(client,env,op)
    movement=db_session.query(PhysicalMovement).one()
    movement.source_handling_transaction_id=None
    db_session.commit()
    response=client.patch(f"/api/v1/operations/transactions/{txn['id']}", headers=env['field_headers'],json={'actual_bags':900,'expected_version':1})
    assert response.status_code==409
    assert db_session.get(PhysicalMovement,movement.id).physical_bags==1000


def test_oversized_bag_input_is_rejected_before_database_write(client, seeded_env):
    env=seeded_env
    response=client.post('/api/v1/operations',headers=env['field_headers'],json={
        'operation_kind':'RECEIPT','operation_subtype':'ROAD_RECEIPT','operation_date':str(date.today()),
        'depot_id':env['depot']['id'],'contractor_id':env['contractor']['id'],'contract_id':env['contract']['id'],
        'commodity_id':env['commodity']['id'],'expected_bags':2**40})
    assert response.status_code==422


def test_an_edit_cannot_bypass_conflict_detection_by_omitting_version(client,seeded_env,db_session):
    env=seeded_env
    ready_field(db_session,env)
    op=_create_op(client,env['field_headers'],env)
    txn=transaction(client,env,op)
    response=client.patch(f"/api/v1/operations/transactions/{txn['id']}",headers=env['field_headers'],json={'actual_bags':900})
    assert response.status_code==428


def test_payments_reject_fractional_paise_instead_of_silent_database_rounding():
    from app.schemas import PaymentRecordRequest
    with pytest.raises(ValidationError):
        PaymentRecordRequest(payment_date=date.today(),amount='0.005',payment_reference='SYNTHETIC-ONLY')
