"""Reproductions from the December 2026 audit. All data is synthetic and local."""
from datetime import date
from decimal import Decimal
from io import BytesIO

import pytest
from openpyxl import load_workbook

from app.models import ContractRate, User, Workslip, Bill, PhysicalMovement, HandlingTransaction
from app.services.exports import generate_table_excel, generate_table_pdf
from tests.conftest import auth_headers, login_token
from tests.test_mandatory_cases import _create_op


def approved_transactions(client, env, db, *, distances=(2, 4)):
    op = _create_op(client, env, expected_bags=200)
    aid = env['activities']['DIRECT_WAGON_TO_TRUCK']
    rate = db.query(ContractRate).filter_by(contract_id=env['contract']['id'], activity_type_id=aid).one()
    rate.unit_of_measurement = 'PER_MT_KM'
    rate.effective_rate = Decimal('10')
    db.commit()
    ids = []
    for i, distance in enumerate(distances):
        r = client.post('/api/v1/operations/transactions', headers=env['field_headers'], json={
            'operation_id': op['id'], 'transaction_date': date.today().isoformat(),
            'source_location': 'Test wagon', 'destination_location': f'Test depot {i}',
            'activity_type_id': aid, 'actual_bags': 100, 'weight_mt': '5', 'distance_km': distance,
        })
        assert r.status_code == 201, r.text
        ids.append(r.json()['id'])
        r = client.post(f"/api/v1/operations/transactions/{ids[-1]}/verify", headers=env['admin_headers'], json={'action': 'APPROVED'})
        assert r.status_code == 200, r.text
    return op, ids


def workslip(client, env, op, **extra):
    return client.post('/api/v1/workslips/generate', headers=env['admin_headers'], json={
        'workslip_date': date.today().isoformat(), 'contractor_id': env['contractor']['id'],
        'contract_id': env['contract']['id'], 'depot_id': env['depot']['id'],
        'operation_id': op['id'], 'operation_kind': 'RECEIPT', **extra,
    })


def test_password_reset_revokes_existing_session(client, seeded_env):
    env = seeded_env
    r = client.post(f"/api/v1/users/{env['field_user']['id']}/reset-password", headers=env['admin_headers'],
                    json={'new_temporary_password': 'NewTemporary@456'})
    assert r.status_code == 200
    assert client.get('/api/v1/auth/me', headers=env['field_headers']).status_code == 401
    fresh = auth_headers(login_token(client, 'field1', 'NewTemporary@456'))
    assert client.get('/api/v1/auth/me', headers=fresh).status_code == 200


def test_forged_forwarded_headers_cannot_bypass_login_limit(client, seeded_env):
    for index in range(5):
        r = client.post('/api/v1/auth/login', headers={'X-Forwarded-For': f'192.0.2.{index}'},
                        json={'username': 'field1', 'password': 'WrongPasswordOnly'})
        assert r.status_code == 401
    r = client.post('/api/v1/auth/login', headers={'X-Forwarded-For': '192.0.2.250'},
                    json={'username': 'field1', 'password': 'WrongPasswordOnly'})
    assert r.status_code == 429


def test_password_change_revokes_old_token_and_returns_replacement(client, seeded_env):
    r = client.post('/api/v1/auth/change-password', headers=seeded_env['field_headers'],
                    json={'current_password': 'FieldPass@123', 'new_password': 'ChangedField@123'})
    assert r.status_code == 200
    assert client.get('/api/v1/auth/me', headers=seeded_env['field_headers']).status_code == 401
    assert client.get('/api/v1/auth/me', headers=auth_headers(r.json()['access_token'])).status_code == 200


def test_module_permission_enforced_on_generic_transaction_api(client, seeded_env):
    op = _create_op(client, seeded_env)
    r = client.patch(f"/api/v1/users/{seeded_env['field_user']['id']}", headers=seeded_env['admin_headers'], json={'module_permissions': ['dashboard']})
    assert r.status_code == 200
    r = client.post('/api/v1/operations/transactions', headers=seeded_env['field_headers'], json={
        'operation_id': op['id'], 'transaction_date': date.today().isoformat(),
        'source_location': 'Wagon', 'destination_location': 'Truck',
        'activity_type_id': seeded_env['activities']['DIRECT_WAGON_TO_TRUCK'], 'actual_bags': 10,
    })
    assert r.status_code == 403


def test_unknown_operation_workflow_action_is_rejected(client, seeded_env):
    op = _create_op(client, seeded_env)
    r = client.post(f"/api/v1/operations/{op['id']}/workflow", headers=seeded_env['field_headers'], json={'action': 'UNRECOGNIZED'})
    assert r.status_code in (400, 422)
    assert client.get(f"/api/v1/operations/{op['id']}", headers=seeded_env['admin_headers']).json()['status'] == 'IN_PROGRESS'


def test_workslip_uses_each_transaction_distance(client, seeded_env, db_session):
    op, _ = approved_transactions(client, seeded_env, db_session)
    r = workslip(client, seeded_env, op)
    assert r.status_code == 201, r.text
    assert Decimal(r.json()['total_amount']) == Decimal('300.00')  # 5*2*10 + 5*4*10


def test_workslip_filters_operation_kind(client, seeded_env, db_session):
    op, _ = approved_transactions(client, seeded_env, db_session)
    r = workslip(client, seeded_env, op, operation_kind='ISSUE')
    assert r.status_code == 400


def test_workslip_rejects_wrong_contractor(client, seeded_env, db_session):
    op, _ = approved_transactions(client, seeded_env, db_session)
    other = client.post('/api/v1/masters/contractors', headers=seeded_env['admin_headers'], json={'code': 'OTHER', 'name': 'Other synthetic contractor'}).json()
    assert workslip(client, seeded_env, op, contractor_id=other['id']).status_code == 400


def test_cancelled_workslip_cannot_be_reapproved(client, seeded_env, db_session):
    op, _ = approved_transactions(client, seeded_env, db_session)
    ws = workslip(client, seeded_env, op).json()
    url = f"/api/v1/workslips/{ws['id']}/status"
    assert client.post(url, headers=seeded_env['admin_headers'], json={'status': 'CANCELLED', 'reason': 'Test cancellation'}).status_code == 200
    assert client.post(url, headers=seeded_env['admin_headers'], json={'status': 'APPROVED', 'reason': 'Attempt reopening'}).status_code == 409


def test_cancelled_bill_cannot_be_reapproved(client, seeded_env, db_session):
    op, _ = approved_transactions(client, seeded_env, db_session)
    ws = workslip(client, seeded_env, op).json()
    ah = seeded_env['admin_headers']
    assert client.post(f"/api/v1/workslips/{ws['id']}/status", headers=ah, json={'status': 'APPROVED'}).status_code == 200
    r = client.post('/api/v1/bills/generate', headers=ah, json={
        'bill_date': date.today().isoformat(), 'billing_period_from': date.today().isoformat(),
        'billing_period_to': date.today().isoformat(), 'contract_id': seeded_env['contract']['id'],
        'contractor_id': seeded_env['contractor']['id'], 'depot_id': seeded_env['depot']['id'], 'workslip_ids': [ws['id']],
    })
    assert r.status_code == 201, r.text
    url = f"/api/v1/bills/{r.json()['id']}/status"
    assert client.post(url, headers=ah, json={'status': 'CANCELLED', 'reason': 'Test cancellation'}).status_code == 200
    assert client.post(url, headers=ah, json={'status': 'APPROVED'}).status_code == 409


@pytest.mark.parametrize('text', ['=1+1', '+SUM(1,2)', '-1+2', '@SUM(A1:A2)', '\t=1+1'])
def test_export_neutralizes_untrusted_spreadsheet_formula(text):
    data = generate_table_excel('Test', text, [[text]], ['Value'], [[text]], [text])
    ws = load_workbook(BytesIO(data)).active
    for row in ws:
        for cell in row:
            assert cell.data_type != 'f'
    assert any(str(c.value).startswith("'") for row in ws for c in row if c.value)


def test_pdf_escapes_user_markup():
    data = generate_table_pdf('Title <unclosed', 'Subtitle', [], ['Description'], [['A < B & C <b>literal</b>']], None)
    assert data.startswith(b'%PDF')


def test_overlong_bcrypt_password_is_validation_error(client, seeded_env):
    r = client.post('/api/v1/users', headers=seeded_env['admin_headers'], json={
        'username': 'unicode-password', 'full_name': 'Synthetic Unicode', 'temporary_password': 'अ' * 30,
    })
    assert r.status_code == 422


def test_health_checks_database_readiness(client, db_session, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError('synthetic database outage - do not expose this')
    monkeypatch.setattr(db_session, 'execute', fail)
    r = client.get('/health')
    assert r.status_code == 503
    assert 'synthetic' not in r.text


def test_physical_correction_and_cancellation_update_reconciliation(client, seeded_env, db_session):
    op = _create_op(client, seeded_env)
    r = client.post('/api/v1/operations/transactions', headers=seeded_env['field_headers'], json={
        'operation_id': op['id'], 'transaction_date': date.today().isoformat(),
        'source_location': 'Synthetic wagon', 'destination_location': 'Synthetic truck',
        'activity_type_id': seeded_env['activities']['DIRECT_WAGON_TO_TRUCK'], 'actual_bags': 400,
        'record_physical_movement': True,
    })
    assert r.status_code == 201, r.text
    tid = r.json()['id']
    r = client.patch(f'/api/v1/operations/transactions/{tid}', headers=seeded_env['field_headers'], json={'expected_version': 1, 'actual_bags': 350})
    assert r.status_code == 200, r.text
    detail = client.get(f"/api/v1/operations/{op['id']}", headers=seeded_env['admin_headers']).json()
    assert detail['actual_physical_bags'] == 350
    assert db_session.query(PhysicalMovement).filter_by(handling_transaction_id=tid).one().physical_bags == 350
    r = client.post(f'/api/v1/operations/transactions/{tid}/verify', headers=seeded_env['admin_headers'], json={'action': 'CANCELLED', 'remarks': 'Synthetic cancellation'})
    assert r.status_code == 200, r.text
    detail = client.get(f"/api/v1/operations/{op['id']}", headers=seeded_env['admin_headers']).json()
    assert detail['actual_physical_bags'] == 0


def test_logout_and_suspension_invalidate_sessions(client, seeded_env):
    fh, ah = seeded_env['field_headers'], seeded_env['admin_headers']
    assert client.post('/api/v1/auth/logout', headers=fh).status_code == 200
    assert client.get('/api/v1/auth/me', headers=fh).status_code == 401
    fh = auth_headers(login_token(client, 'field1', 'FieldPass@123'))
    for state in ('SUSPENDED', 'ACTIVE'):
        assert client.patch(f"/api/v1/users/{seeded_env['field_user']['id']}", headers=ah, json={'status': state}).status_code == 200
    assert client.get('/api/v1/auth/me', headers=fh).status_code == 401


def test_temporary_password_cannot_bypass_frontend_gate(client, seeded_env):
    ah = seeded_env['admin_headers']
    assert client.post(f"/api/v1/users/{seeded_env['field_user']['id']}/reset-password", headers=ah,
                       json={'new_temporary_password': 'TemporaryReset@456'}).status_code == 200
    fh = auth_headers(login_token(client, 'field1', 'TemporaryReset@456'))
    assert client.get('/api/v1/auth/me', headers=fh).status_code == 200
    assert client.get('/api/v1/operations', headers=fh).status_code == 403


def test_new_workslip_reference_still_scans():
    from app.services.references import document_reference
    from app.services.workslip_photo import workslip_references
    reference = document_reference('WS', date.today())
    assert workslip_references(reference) == [reference]


@pytest.mark.parametrize('field,value', [('unit_of_measurement', 'MISSPELLED'), ('rate_mode', 'CUSTOM_UNKNOWN'), ('sor_percent_adjustment', '-101')])
def test_invalid_contract_rate_inputs_fail_closed(client, seeded_env, field, value):
    payload = {'contract_id': seeded_env['contract']['id'], 'activity_type_id': seeded_env['activities']['WAFERY'],
               'schedule_item_number': 'SYNTHETIC', 'description': 'Synthetic rate only',
               'unit_of_measurement': 'PER_BAG', 'rate_mode': 'FIXED', 'base_rate': '2.50', 'effective_from': '2026-01-01', field: value}
    assert client.post('/api/v1/contracts/rates', headers=seeded_env['admin_headers'], json=payload).status_code == 422


def test_parallel_workslip_requests_cannot_duplicate_quantities(client, seeded_env, db_session):
    if db_session.bind.dialect.name != 'postgresql':
        pytest.skip('Requires real PostgreSQL row locks and independent sessions.')
    from concurrent.futures import ThreadPoolExecutor
    from sqlalchemy.orm import sessionmaker
    from app.main import app
    from app.database import get_db
    op, ids = approved_transactions(client, seeded_env, db_session)
    factory = sessionmaker(bind=db_session.bind)
    original = app.dependency_overrides[get_db]
    def isolated_request_db():
        with factory() as session:
            yield session
    app.dependency_overrides[get_db] = isolated_request_db
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: workslip(client, seeded_env, op), range(2)))
        assert sorted(r.status_code for r in results) == [201, 409]
        from app.models import WorkslipTransactionLink
        assert sum(row.included_bags for row in db_session.query(WorkslipTransactionLink).filter_by(is_active=True)) == 200
    finally:
        app.dependency_overrides[get_db] = original


@pytest.mark.parametrize('unit,expected_quantity,expected_amount', [
    ('PER_BAG', '1000', '2500'), ('PER_100_BAGS', '1000', '25'),
    ('PER_1000_BAGS', '1000', '2.5'), ('PER_QUINTAL', '500', '1250'),
    ('PER_MT', '50', '125'), ('PER_MT_KM', '50', '250'),
    ('PER_TRUCK', '3', '7.5'), ('PER_TRIP', '3', '7.5'), ('PER_WAGON', '3', '7.5'), ('CUSTOM', '3', '7.5'),
])
def test_billing_units_use_decimal_arithmetic(unit, expected_quantity, expected_amount):
    from app.services.billing import calculate_line_amount
    quantity, amount = calculate_line_amount(unit_of_measurement=unit, bags=1000, weight_mt=Decimal('50'),
                                             rate=Decimal('2.50'), distance_km=Decimal('2'), count_units=Decimal('3'))
    assert quantity == Decimal(expected_quantity)
    assert amount == Decimal(expected_amount)


def test_billing_rounding_sor_and_deductions():
    from app.services.billing import apply_rounding, calculate_bill_totals, calculate_line_amount, compute_effective_rate
    assert apply_rounding(Decimal('1.505')) == Decimal('1.51')
    assert apply_rounding(Decimal('1.50'), 'NEAREST_RUPEE') == Decimal('2.00')
    assert apply_rounding(Decimal('1.99'), 'FLOOR_RUPEE') == Decimal('1.00')
    assert compute_effective_rate(Decimal('100'), 'SOR_PERCENT', Decimal('-40')) == Decimal('60.0000')
    assert compute_effective_rate(Decimal('100'), 'SOR_PERCENT', Decimal('20')) == Decimal('120.0000')
    totals = calculate_bill_totals(gross_amount=Decimal('3250'), authorized_recoveries=Decimal('250'))
    assert totals['net_payable_amount'] == Decimal('3000.00')
    with pytest.raises(ValueError):
        calculate_line_amount(unit_of_measurement='UNKNOWN', bags=1000, weight_mt=Decimal('50'), rate=Decimal('2.5'))


@pytest.mark.parametrize('size', [21, 42, 58, 100])
def test_synthetic_rake_sizes_are_not_hardcoded(client, seeded_env, size):
    import io
    from openpyxl import Workbook
    op = _create_op(client, seeded_env, expected_bags=size * 100)
    book = Workbook()
    book.active.append(['wagon_number', 'wagon_type', 'expected_bags', 'expected_weight_mt', 'remarks'])
    for i in range(size):
        book.active.append([f'SYN-{i:06d}', 'BCN', 100, 5, 'Synthetic only'])
    stream = io.BytesIO()
    book.save(stream)
    r = client.post(f"/api/v1/operations/{op['id']}/wagons/import-excel", headers=seeded_env['admin_headers'],
                    files={'file': ('synthetic.xlsx', stream.getvalue(), 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')})
    assert r.status_code == 200, r.text
    assert len(client.get(f"/api/v1/operations/{op['id']}/wagons", headers=seeded_env['field_headers']).json()) == size


def test_trip_rate_counts_distinct_trips_instead_of_gang_entries(client, seeded_env, db_session):
    op, ids = approved_transactions(client, seeded_env, db_session)
    ah = seeded_env['admin_headers']
    truck = client.post('/api/v1/trucks', headers=ah, json={'registration_number': 'SYNTRUCK01', 'contractor_id': seeded_env['contractor']['id']}).json()
    trip = client.post('/api/v1/trucks/trips', headers=ah, json={
        'truck_id': truck['id'], 'operation_id': op['id'], 'trip_date': date.today().isoformat(),
        'commodity_id': seeded_env['commodity']['id'], 'source_location': 'Synthetic A', 'destination_location': 'Synthetic B',
        'status': 'TRIP_COMPLETED', 'bags_loaded': 200, 'bags_unloaded': 200,
    })
    assert trip.status_code == 201, trip.text
    for txn in db_session.query(HandlingTransaction).filter(HandlingTransaction.id.in_(ids)):
        txn.truck_id, txn.truck_trip_id = truck['id'], trip.json()['id']
    rate = db_session.query(ContractRate).filter_by(contract_id=seeded_env['contract']['id'], activity_type_id=seeded_env['activities']['DIRECT_WAGON_TO_TRUCK']).one()
    rate.unit_of_measurement = 'PER_TRIP'
    db_session.commit()
    response = workslip(client, seeded_env, op)
    assert response.status_code == 201, response.text
    assert Decimal(response.json()['total_amount']) == Decimal('10.00')


def create_approved_bill(client, env, db):
    op, _ = approved_transactions(client, env, db)
    ws = workslip(client, env, op).json()
    ah = env['admin_headers']
    assert client.post(f"/api/v1/workslips/{ws['id']}/status", headers=ah, json={'status': 'APPROVED'}).status_code == 200
    r = client.post('/api/v1/bills/generate', headers=ah, json={
        'bill_date': date.today().isoformat(), 'billing_period_from': date.today().isoformat(), 'billing_period_to': date.today().isoformat(),
        'contract_id': env['contract']['id'], 'contractor_id': env['contractor']['id'], 'depot_id': env['depot']['id'], 'workslip_ids': [ws['id']],
    })
    assert r.status_code == 201, r.text
    bill = r.json()
    assert client.post(f"/api/v1/bills/{bill['id']}/status", headers=ah, json={'status': 'APPROVED'}).status_code == 200
    return bill


def test_payment_retry_does_not_repeat_committed_amount(client, seeded_env, db_session):
    bill = create_approved_bill(client, seeded_env, db_session)
    url = f"/api/v1/bills/{bill['id']}/payments"
    payload = {'payment_date': date.today().isoformat(), 'amount': '100', 'payment_reference': 'SYNTHETIC-REF-001'}
    for _ in range(2):
        assert client.post(url, headers=seeded_env['admin_headers'], json=payload).status_code == 201
    db_session.expire_all()
    assert db_session.get(Bill, bill['id']).paid_amount == Decimal('100.00')
    assert client.post(f"/api/v1/bills/{bill['id']}/status", headers=seeded_env['admin_headers'], json={'status': 'CANCELLED'}).status_code == 409


def test_parallel_payments_cannot_exceed_remaining_balance(client, seeded_env, db_session):
    if db_session.bind.dialect.name != 'postgresql':
        pytest.skip('Requires real PostgreSQL row locks and independent sessions.')
    from concurrent.futures import ThreadPoolExecutor
    from sqlalchemy.orm import sessionmaker
    from app.main import app
    from app.database import get_db
    bill = create_approved_bill(client, seeded_env, db_session)
    factory = sessionmaker(bind=db_session.bind)
    original = app.dependency_overrides[get_db]
    def isolated_request_db():
        with factory() as session:
            yield session
    app.dependency_overrides[get_db] = isolated_request_db
    try:
        def pay(index):
            return client.post(f"/api/v1/bills/{bill['id']}/payments", headers=seeded_env['admin_headers'], json={
                'payment_date': date.today().isoformat(), 'amount': '200', 'payment_reference': f'SYNTHETIC-PARALLEL-{index}',
            })
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(pay, range(2)))
        assert sorted(r.status_code for r in results) == [201, 400]
        db_session.expire_all()
        assert db_session.get(Bill, bill['id']).paid_amount == Decimal('200.00')
    finally:
        app.dependency_overrides[get_db] = original
