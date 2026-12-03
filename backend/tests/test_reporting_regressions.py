from datetime import date
from .test_mandatory_cases import _create_op
from .test_audit_regressions import ready_field, transaction


def test_report_search_totals_and_export_match_the_filtered_rows(client, seeded_env, db_session):
    env = seeded_env
    ready_field(db_session, env)
    first = _create_op(client, env['field_headers'], env, expected_bags=1000)
    _create_op(client, env['field_headers'], env, expected_bags=2000)
    response = client.get('/api/v1/reports/daily_receipt', headers=env['admin_headers'], params={'search': first['operation_number']})
    assert response.status_code == 200
    assert response.json()['total_count'] == 1
    assert response.json()['totals'][5] == '1000'
    exported = client.get('/api/v1/reports/daily_receipt/export/excel', headers=env['admin_headers'], params={'search': first['operation_number']})
    from openpyxl import load_workbook
    import io
    sheet = load_workbook(io.BytesIO(exported.content)).active
    operation_rows = [row for row in sheet.values if row and str(row[0]).startswith('RCP-')]
    assert len(operation_rows) == 1


def test_wagon_reports_honor_the_date_range(client, seeded_env, db_session):
    env = seeded_env
    ready_field(db_session, env)
    op = _create_op(client, env['field_headers'], env)
    client.post('/api/v1/operations/wagons', headers=env['field_headers'], json={
        'operation_id': op['id'], 'wagon_number': 'TEST-DATE', 'commodity_id': env['commodity']['id'], 'expected_bags': 1000})
    report = client.get('/api/v1/reports/wagon_handling?date_from=2099-01-01&date_to=2099-01-02', headers=env['admin_headers']).json()
    assert report['total_count'] == 0


def test_empty_scope_dashboard_and_drilldown_reveal_nothing(client, seeded_env, db_session):
    from app.models import User
    env = seeded_env
    ready_field(db_session, env)
    op = _create_op(client, env['admin_headers'], env)
    client.post('/api/v1/operations/wagons', headers=env['admin_headers'], json={
        'operation_id': op['id'], 'wagon_number': 'TEST-SCOPE', 'commodity_id': env['commodity']['id'], 'expected_bags': 1000})
    field = db_session.get(User, env['field_user']['id'])
    field.locations.clear()
    db_session.commit()
    summary = client.get('/api/v1/dashboard/summary', headers=env['field_headers']).json()
    assert summary['kpis']['total_wagons'] == 0
    assert client.get('/api/v1/dashboard/drilldown/pending_wagons', headers=env['field_headers']).json() == []


def test_cancelled_operation_is_removed_from_active_totals(client, seeded_env, db_session):
    env = seeded_env
    ready_field(db_session, env)
    op = _create_op(client, env['field_headers'], env)
    transaction(client, env, op)
    assert client.post(f"/api/v1/operations/{op['id']}/workflow", headers=env['admin_headers'], json={'action': 'CANCELLED', 'remarks': 'Synthetic cancellation'}).status_code == 200
    summary = client.get('/api/v1/dashboard/summary', headers=env['admin_headers']).json()
    assert summary['kpis']['today_receipt_bags'] == 0
    report = client.get('/api/v1/reports/daily_receipt', headers=env['admin_headers']).json()
    assert report['total_count'] == 0
    assistant = client.post('/api/v1/ai/query', headers=env['admin_headers'], json={'question': 'today bags'}).json()
    assert assistant['data']['total_handling_bags'] == 0


def test_dashboard_finance_respects_commodity_filter(client, seeded_env, db_session):
    from .test_financial_regressions import approved_slip, make_bill
    env=seeded_env
    _,_,slip=approved_slip(client,env,db_session)
    assert make_bill(client,env,slip).status_code==201
    unfiltered=client.get('/api/v1/dashboard/summary',headers=env['admin_headers']).json()['kpis']
    filtered=client.get('/api/v1/dashboard/summary?commodity_id=999999',headers=env['admin_headers']).json()['kpis']
    assert unfiltered['generated_workslips']==1 and unfiltered['pending_contractor_bills']==1
    assert filtered['generated_workslips']==0 and filtered['pending_contractor_bills']==0
    assert filtered['total_bill_amount']=='0.00'
