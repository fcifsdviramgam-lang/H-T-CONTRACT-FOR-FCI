from datetime import date, timedelta

import pytest

from app.models import AuditLog, GangAssignment, HandlingTransaction, LabourGang, Operation, PhysicalMovement, Truck, User


def day_payload(env, day=None):
    return {"operation_date": (day or date.today()).isoformat(), "depot_id": env["depot"]["id"],
            "contract_id": env["contract"]["id"], "commodity_id": env["commodity"]["id"]}


def resources(client, env):
    auth = env["field_headers"]
    gang = client.post("/api/v1/labour/gangs", headers=auth, json={
        "gang_code": "DAILY-GANG", "gang_name": "Daily loading gang", "contractor_id": env["contractor"]["id"],
        "assigned_depot_id": env["depot"]["id"], "total_labour_count": 8,
    })
    truck = client.post("/api/v1/trucks", headers=auth, json={"registration_number": "GJ00DL0001", "contractor_id": env["contractor"]["id"]})
    assert gang.status_code == truck.status_code == 201
    return {"gang_id": gang.json()["id"], "truck_id": truck.json()["id"], "bags_loaded": 120, "idempotency_key": "daily-loading-fixture-01"}


def test_daily_issue_opens_same_day_and_filters_operations_by_date(client, seeded_env, db_session):
    auth = seeded_env["field_headers"]
    first = client.post("/api/v1/operations/daily-issue", headers=seeded_env["admin_headers"], json=day_payload(seeded_env))
    assert first.status_code == 201, first.text
    op = first.json()
    assert op["operation_kind"] == "ISSUE" and op["expected_bags"] == op["planned_wagons"] == 0
    assert not op["rakes"] and not op["reused"]
    reopened = client.post("/api/v1/operations/daily-issue", headers=seeded_env["admin_headers"], json=day_payload(seeded_env))
    assert reopened.status_code == 200 and reopened.json()["id"] == op["id"] and reopened.json()["reused"]
    next_day = date.today() + timedelta(days=1)
    other = client.post("/api/v1/operations/daily-issue", headers=seeded_env["admin_headers"], json=day_payload(seeded_env, next_day))
    assert other.status_code == 201 and other.json()["id"] != op["id"]
    listed = client.get(f"/api/v1/operations?operation_kind=ISSUE&operation_date={next_day}", headers=auth).json()
    assert [row["id"] for row in listed] == [other.json()["id"]]
    assert db_session.query(Operation).count() == 2


def test_daily_loading_records_actual_bags_and_stock_once_and_can_be_verified(client, seeded_env, db_session):
    auth = seeded_env["field_headers"]
    op = client.post("/api/v1/operations/daily-issue", headers=seeded_env["admin_headers"], json=day_payload(seeded_env)).json()
    load = resources(client, seeded_env)
    path = f'/api/v1/operations/{op["id"]}/issue-loads'
    saved = client.post(path, headers=auth, json=load)
    assert saved.status_code == 201, saved.text
    assert saved.json()["bags_loaded"] == 120
    txn = db_session.query(HandlingTransaction).one()
    movement = db_session.query(PhysicalMovement).one()
    assignment = db_session.query(GangAssignment).one()
    assert txn.actual_bags == movement.physical_bags == assignment.actual_bags == 120
    assert txn.transaction_date == date.today() and txn.approval_status == "SUBMITTED"
    assert txn.truck_id == assignment.truck_id == load["truck_id"]
    assert txn.gang_id == assignment.gang_id == load["gang_id"]
    assert txn.is_physical_stock_event and assignment.status == "COMPLETED"
    assert db_session.get(Operation, op["id"]).actual_physical_bags == 120
    retry = client.post(path, headers=auth, json=load)
    assert retry.status_code == 201 and retry.json()["deduplicated"]
    assert client.post(path, headers=auth, json={**load, "bags_loaded": 121}).status_code == 409
    assert db_session.query(HandlingTransaction).count() == db_session.query(PhysicalMovement).count() == db_session.query(GangAssignment).count() == 1
    second = client.post(path, headers=auth, json={**load, "idempotency_key": "daily-loading-fixture-02"})
    assert second.status_code == 201
    assert db_session.get(Operation, op["id"]).actual_physical_bags == 240
    approved = client.post(f'/api/v1/operations/{op["id"]}/workflow', headers=seeded_env["admin_headers"], json={"action": "APPROVED"})
    assert approved.status_code == 200
    assert all(t.is_locked and t.approval_status == "APPROVED" for t in db_session.query(HandlingTransaction).all())
    assert client.post(path, headers=auth, json={**load, "idempotency_key": "daily-loading-fixture-03"}).status_code == 403


def test_daily_issue_validates_access_contract_and_loading_quantities(client, seeded_env, db_session):
    auth = seeded_env["field_headers"]
    payload = day_payload(seeded_env)
    path = "/api/v1/operations/daily-issue"
    assert client.post(path, json=payload).status_code == 401
    assert client.post(path, headers=auth, json={**payload, "depot_id": 999999}).status_code == 403
    assert client.post(path, headers=seeded_env["admin_headers"], json={**payload, "contract_id": 999999}).status_code == 400
    assert client.post(path, headers=seeded_env["admin_headers"], json={**payload, "operation_date": "2000-01-01"}).status_code == 400
    op = client.post(path, headers=seeded_env["admin_headers"], json=payload).json()
    load = resources(client, seeded_env)
    target = f'/api/v1/operations/{op["id"]}/issue-loads'
    for bad in (0, -1, 1.5, "120"):
        assert client.post(target, headers=auth, json={**load, "bags_loaded": bad}).status_code == 422
    assert client.post(target, json=load).status_code == 401
    assert client.post(target, headers=auth, json={**load, "gang_id": 999999}).status_code == 400
    db_session.get(Truck, load["truck_id"]).status = "UNAVAILABLE"
    db_session.commit()
    assert client.post(target, headers=auth, json=load).status_code == 400
    db_session.get(Truck, load["truck_id"]).status = "AVAILABLE"
    db_session.get(LabourGang, load["gang_id"]).assigned_depot_id = None
    field = db_session.get(User, seeded_env["field_user"]["id"])
    field.module_permissions = ["receipt"]
    db_session.commit()
    assert client.post(path, headers=auth, json=payload).status_code == 403
    assert client.post(target, headers=auth, json=load).status_code == 403
    assert db_session.query(HandlingTransaction).count() == db_session.query(PhysicalMovement).count() == 0


def test_daily_loading_rolls_back_completed_assignment_on_failure(client, seeded_env, db_session, monkeypatch):
    import app.routers.daily_issue as daily_issue
    auth = seeded_env["field_headers"]
    op = client.post("/api/v1/operations/daily-issue", headers=seeded_env["admin_headers"], json=day_payload(seeded_env)).json()
    load = resources(client, seeded_env)
    def fail(*args, **kwargs):
        raise RuntimeError("Simulated loading save failure")
    monkeypatch.setattr(daily_issue, "create_handling_transaction", fail)
    with pytest.raises(RuntimeError, match="Simulated loading save failure"):
        client.post(f'/api/v1/operations/{op["id"]}/issue-loads', headers=auth, json=load)
    assert db_session.query(GangAssignment).count() == db_session.query(HandlingTransaction).count() == db_session.query(PhysicalMovement).count() == 0
    assert db_session.query(AuditLog).filter_by(action="ISSUE_LOADING_RECORDED").count() == 0


def test_issue_upload_controls_are_disabled_on_api_too(client, seeded_env):
    auth = seeded_env["field_headers"]
    op = client.post("/api/v1/operations/daily-issue", headers=seeded_env["admin_headers"], json=day_payload(seeded_env)).json()
    base = f'/api/v1/operations/{op["id"]}/wagons'
    assert client.get(base + "/import-template", headers=auth).status_code == 400
    result = client.post(base + "/import-excel", headers=auth, files={"file": ("sheet.xlsx", b"unused")})
    assert result.status_code == 400 and "Receipt operations only" in result.json()["detail"]


def test_daily_loading_rejects_a_request_key_from_an_internal_handling_entry(client, seeded_env, db_session):
    auth = seeded_env["field_headers"]
    op = client.post("/api/v1/operations/daily-issue", headers=seeded_env["admin_headers"], json=day_payload(seeded_env)).json()
    load = resources(client, seeded_env)
    internal = client.post("/api/v1/operations/transactions", headers=auth, json={
        "operation_id": op["id"], "transaction_date": op["operation_date"], "source_location": "Godown",
        "destination_location": "Platform", "gang_id": load["gang_id"], "truck_id": load["truck_id"],
        "activity_type_id": seeded_env["activities"]["PILLING"], "actual_bags": 120,
        "idempotency_key": load["idempotency_key"],
    })
    assert internal.status_code == 201
    result = client.post(f'/api/v1/operations/{op["id"]}/issue-loads', headers=auth, json=load)
    assert result.status_code == 409
    assert db_session.query(PhysicalMovement).count() == db_session.query(GangAssignment).count() == 0
