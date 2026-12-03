from concurrent.futures import ThreadPoolExecutor
from datetime import date
import pytest
from sqlalchemy.orm import sessionmaker
from app.database import get_db
from app.main import app
from app.models import Operation, HandlingTransaction, PhysicalMovement, Workslip, BillWorkslipLink, Payment
from .test_audit_regressions import ready_field
from .test_financial_regressions import slip_payload


def test_concurrent_operational_and_financial_writes(client, seeded_env, db_session):
    if db_session.bind.dialect.name != 'postgresql':
        pytest.skip('Requires isolated PostgreSQL transaction and advisory-lock semantics')
    env = seeded_env
    ready_field(db_session, env)
    session_factory = sessionmaker(bind=db_session.bind, autoflush=False)
    previous_override = app.dependency_overrides[get_db]

    def independent_request_session():
        with session_factory() as session:
            try:
                yield session
            except Exception:
                session.rollback()
                raise

    app.dependency_overrides[get_db] = independent_request_session
    db_session.rollback()
    try:
        base = {'operation_kind': 'RECEIPT', 'operation_subtype': 'RAILWAY_RECEIPT', 'operation_date': date.today().isoformat(),
            'depot_id': env['depot']['id'], 'contractor_id': env['contractor']['id'], 'contract_id': env['contract']['id'],
            'commodity_id': env['commodity']['id'], 'expected_bags': 1000}
        with ThreadPoolExecutor(max_workers=8) as workers:
            responses = list(workers.map(lambda number: client.post('/api/v1/operations', headers=env['field_headers'],
                json={**base, 'idempotency_key': f'synthetic-concurrent-op-{number}'}), range(20)))
        assert all(response.status_code == 201 for response in responses), [response.status_code for response in responses]
        assert len({response.json()['operation_number'] for response in responses}) == 20
        op = responses[0].json()
        body = {'operation_id': op['id'], 'transaction_date': date.today().isoformat(), 'source_location': 'Test source',
            'destination_location': 'Test destination', 'activity_type_id': env['activities']['WAGON_UNLOADING'],
            'actual_bags': 1000, 'record_physical_movement': True, 'idempotency_key': 'synthetic-concurrent-retry'}
        with ThreadPoolExecutor(max_workers=8) as workers:
            retries = list(workers.map(lambda _: client.post('/api/v1/operations/transactions', headers=env['field_headers'], json=body), range(20)))
        assert all(response.status_code == 201 for response in retries)
        ids = {response.json()['id'] for response in retries}
        assert len(ids) == 1
        txn_id = ids.pop()
        db_session.expire_all()
        assert db_session.query(HandlingTransaction).count() == 1
        assert db_session.query(PhysicalMovement).count() == 1
        with ThreadPoolExecutor(max_workers=2) as workers:
            edits = list(workers.map(lambda bags: client.patch(f'/api/v1/operations/transactions/{txn_id}', headers=env['field_headers'],
                json={'expected_version': 1, 'actual_bags': bags}), [900, 950]))
        assert sorted(response.status_code for response in edits) == [200, 409]
        verified = client.post(f'/api/v1/operations/transactions/{txn_id}/verify', headers=env['admin_headers'], json={'action': 'VERIFIED'})
        assert verified.status_code == 200
        with ThreadPoolExecutor(max_workers=2) as workers:
            slips = list(workers.map(lambda _: client.post('/api/v1/workslips/generate', headers=env['admin_headers'], json=slip_payload(env, op)), range(2)))
        assert sorted(response.status_code for response in slips) == [201, 409]
        slip = next(response.json() for response in slips if response.status_code == 201)
        client.post(f"/api/v1/workslips/{slip['id']}/status", headers=env['admin_headers'], json={'status': 'APPROVED'})
        bill_body = {'bill_date': date.today().isoformat(), 'contractor_id': env['contractor']['id'], 'contract_id': env['contract']['id'],
            'depot_id': env['depot']['id'], 'billing_period_from': date.today().isoformat(), 'billing_period_to': date.today().isoformat(), 'workslip_ids': [slip['id']]}
        with ThreadPoolExecutor(max_workers=2) as workers:
            bills = list(workers.map(lambda _: client.post('/api/v1/bills/generate', headers=env['admin_headers'], json=bill_body), range(2)))
        assert sum(response.status_code == 201 for response in bills) == 1
        assert all(response.status_code in (201, 400, 409) for response in bills)
        bill = next(response.json() for response in bills if response.status_code == 201)
        client.post(f"/api/v1/bills/{bill['id']}/status", headers=env['admin_headers'], json={'status': 'APPROVED'})
        payment = {'payment_date': date.today().isoformat(), 'amount': '1500', 'payment_reference': 'SYNTHETIC-CONCURRENT'}
        with ThreadPoolExecutor(max_workers=2) as workers:
            payments = list(workers.map(lambda _: client.post(f"/api/v1/bills/{bill['id']}/payments", headers=env['admin_headers'], json=payment), range(2)))
        assert all(response.status_code == 201 for response in payments)
        db_session.expire_all()
        assert db_session.query(Payment).count() == 1
        assert db_session.query(BillWorkslipLink).filter(BillWorkslipLink.is_active == True).count() == 1
    finally:
        app.dependency_overrides[get_db] = previous_override
