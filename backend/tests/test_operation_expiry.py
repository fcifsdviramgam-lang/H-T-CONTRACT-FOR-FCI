from datetime import date

from app.models import Operation
from tests.test_receipt_dispatch_sheet import payload, post_receipt, sheet


def test_admin_receipt_expiry_is_persisted_and_visible_to_assigned_field_user(client, seeded_env, db_session):
    details = {**payload(seeded_env), 'expiry_date': '2027-01-31'}
    response = post_receipt(client, seeded_env['admin_headers'], details, sheet([('EXPIRY-W01', 100, 5)]))
    assert response.status_code == 201, response.text
    operation = response.json()
    assert operation['expiry_date'] == '2027-01-31'
    db_session.expire_all()
    assert db_session.get(Operation, operation['id']).expiry_date == date(2027, 1, 31)
    field = seeded_env['field_headers']
    assert client.get(f"/api/v1/operations/{operation['id']}", headers=field).json()['expiry_date'] == '2027-01-31'
    assert client.get('/api/v1/operations?operation_kind=RECEIPT', headers=field).json()[0]['expiry_date'] == '2027-01-31'


def test_receipt_expiry_is_optional_and_does_not_block_later_work(client, seeded_env):
    details = {**payload(seeded_env), 'operation_date': '2026-01-01', 'expiry_date': '2026-01-02'}
    response = client.post('/api/v1/operations', headers=seeded_env['admin_headers'], json=details)
    assert response.status_code == 201, response.text
    operation = response.json()
    work = client.post('/api/v1/operations/transactions', headers=seeded_env['field_headers'], json={
        'operation_id': operation['id'], 'transaction_date': '2026-01-03',
        'activity_type_id': seeded_env['activities']['PILLING'], 'actual_bags': 10,
        'source_location': 'Siding', 'destination_location': 'Godown',
    })
    assert work.status_code == 201, work.text
    details.pop('expiry_date')
    details['idempotency_key'] = 'receipt-without-expiry'
    optional = client.post('/api/v1/operations', headers=seeded_env['admin_headers'], json=details)
    assert optional.status_code == 201, optional.text
    assert optional.json()['expiry_date'] is None


def test_receipt_expiry_before_operation_date_is_rejected(client, seeded_env, db_session):
    details = {**payload(seeded_env), 'operation_date': '2026-02-01', 'expiry_date': '2026-01-31'}
    response = client.post('/api/v1/operations', headers=seeded_env['admin_headers'], json=details)
    assert response.status_code == 422, response.text
    assert db_session.query(Operation).count() == 0
