from datetime import date, timedelta

import pytest

from app.models import AuditLog, GangAssignment, HandlingTransaction, LabourGang, Operation, PhysicalMovement, User, UserLocation
from tests.test_daily_issue import day_payload, resources


def issue_setup(client, env):
    result = client.post("/api/v1/operations/daily-issue", headers=env["admin_headers"], json=day_payload(env))
    assert result.status_code == 201, result.text
    issue = result.json()
    crew = resources(client, env)
    values = {"gang_id": crew["gang_id"], "truck_id": crew["truck_id"], "planned_bags": 120,
              "activity_type_id": env["activities"]["GODOWN_TO_TRUCK_LOADING"]}
    path = f'/api/v1/operations/{issue["id"]}/issue-truck-assignments'
    result = client.post(path, headers=env["field_headers"], json=values)
    assert result.status_code == 201, result.text
    return issue, crew, result.json()["created_assignment_ids"][0], path, values


def work_path(assignment):
    return f"/api/v1/operations/allocations/{assignment}/issue-work"


def test_issue_allots_first_and_records_actual_loading_and_stock_once(client, seeded_env, db_session):
    issue, crew, assignment, allot_path, values = issue_setup(client, seeded_env)
    field, admin = seeded_env["field_headers"], seeded_env["admin_headers"]
    row = db_session.get(GangAssignment, assignment)
    assert row.planned_bags == 120 and row.actual_bags == 0 and row.status == "IN_PROGRESS"
    assert db_session.get(Operation, issue["id"]).actual_physical_bags == 0
    assert db_session.query(PhysicalMovement).count() == db_session.query(HandlingTransaction).count() == 0
    assert client.post(allot_path, headers=field, json=values).status_code == 409
    data = {"actual_bags": 110, "work_date": date.today().isoformat(), "remarks": "Truck loading completed"}
    result = client.post(work_path(assignment), headers=field, json=data)
    assert result.status_code == 201, result.text
    row = db_session.get(GangAssignment, assignment)
    assert row.planned_bags == 120 and row.actual_bags == 110 and row.status == "COMPLETED"
    tx = db_session.query(HandlingTransaction).one()
    assert tx.actual_bags == 110 and tx.gang_id == crew["gang_id"] and tx.truck_id == crew["truck_id"]
    assert tx.is_physical_stock_event and tx.approval_status == "SUBMITTED" and tx.transaction_date == date.today()
    assert db_session.query(PhysicalMovement).one().physical_bags == 110
    assert db_session.get(Operation, issue["id"]).actual_physical_bags == 110
    assert db_session.get(LabourGang, crew["gang_id"]).availability_status == "AVAILABLE"
    assert client.post(work_path(assignment), headers=field, json=data).json()["deduplicated"]
    assert client.post(work_path(assignment), headers=field, json={**data, "actual_bags": 111}).status_code == 409
    assert client.patch(f"/api/v1/operations/allocations/{assignment}", headers=field, json={"status": "IN_PROGRESS"}).status_code == 409
    assert db_session.query(GangAssignment).count() == db_session.query(HandlingTransaction).count() == db_session.query(PhysicalMovement).count() == 1
    assert db_session.query(AuditLog).filter_by(action="ISSUE_GANG_WORK_RECORDED").count() == 1
    assert client.post(f'/api/v1/operations/{issue["id"]}/workflow', headers=admin, json={"action": "APPROVED"}).status_code == 200
    assert client.post(work_path(assignment), headers=field, json=data).json()["deduplicated"]
    assert client.post(f'/api/v1/operations/transactions/{tx.id}/authorize-correction', headers=admin,
        json={"actual_bags": 105, "reason": "Corrected actual loaded bag count"}).status_code == 200
    monitor = client.get(f'/api/v1/operations/{issue["id"]}/live-monitor', headers=field).json()[0]
    assert monitor["actual_bags"] == 105 and monitor["balance_bags"] == 15


def test_issue_gang_remains_engaged_until_all_truck_allotments_finish(client, seeded_env, db_session):
    issue, crew, first, path, values = issue_setup(client, seeded_env)
    field = seeded_env["field_headers"]
    truck = client.post("/api/v1/trucks", headers=field,
        json={"registration_number": "GJ00AL0002", "contractor_id": seeded_env["contractor"]["id"]}).json()
    second = client.post(path, headers=field, json={**values, "truck_id": truck["id"]})
    assert second.status_code == 201
    data = {"actual_bags": 100, "work_date": date.today().isoformat()}
    assert client.post(work_path(first), headers=field, json=data).status_code == 201
    assert db_session.get(LabourGang, crew["gang_id"]).availability_status == "ENGAGED"
    assert client.post(work_path(second.json()["created_assignment_ids"][0]), headers=field, json=data).status_code == 201
    assert db_session.get(LabourGang, crew["gang_id"]).availability_status == "AVAILABLE"
    assert db_session.get(Operation, issue["id"]).actual_physical_bags == 200
    assert db_session.query(PhysicalMovement).count() == 2


def test_issue_completion_checks_quantities_dates_scope_and_operation_locks(client, seeded_env, db_session):
    issue, crew, assignment, path, values = issue_setup(client, seeded_env)
    field = seeded_env["field_headers"]
    target = work_path(assignment)
    data = {"actual_bags": 100, "work_date": date.today().isoformat()}
    assert client.post(target, json=data).status_code == 401
    for bad in (0, -1, 1.2, "100", True):
        assert client.post(target, headers=field, json={**data, "actual_bags": bad}).status_code == 422
    for day in (date.today() - timedelta(days=1), date.today() + timedelta(days=1)):
        assert client.post(target, headers=field, json={**data, "work_date": day.isoformat()}).status_code == 400
    user = db_session.get(User, seeded_env["field_user"]["id"])
    user.module_permissions = ["receipt"]
    db_session.commit()
    assert client.post(target, headers=field, json=data).status_code == 403
    user.module_permissions = ["issue"]
    creator = db_session.get(Operation, issue["id"]).created_by_id
    db_session.get(Operation, issue["id"]).created_by_id = user.id
    db_session.commit(); db_session.expire_all()
    assert client.post(target, headers=field, json=data).status_code == 403
    db_session.get(Operation, issue["id"]).created_by_id = creator
    db_session.query(UserLocation).filter_by(user_id=user.id).delete()
    db_session.commit(); db_session.expire_all()
    assert client.post(target, headers=field, json=data).status_code == 403
    db_session.get(Operation, issue["id"]).is_locked = True
    db_session.commit()
    assert client.post(target, headers=seeded_env["admin_headers"], json=data).status_code == 403
    assert db_session.query(PhysicalMovement).count() == db_session.query(HandlingTransaction).count() == 0


def test_issue_completion_rolls_back_assignment_gang_and_stock_on_failure(client, seeded_env, db_session, monkeypatch):
    import app.routers.receipt_work as work
    issue, crew, assignment, path, values = issue_setup(client, seeded_env)
    def fail(*args, **kwargs):
        raise RuntimeError("Simulated assigned loading failure")
    monkeypatch.setattr(work, "create_handling_transaction", fail)
    with pytest.raises(RuntimeError, match="Simulated assigned loading failure"):
        client.post(work_path(assignment), headers=seeded_env["field_headers"],
            json={"actual_bags": 100, "work_date": date.today().isoformat()})
    row = db_session.get(GangAssignment, assignment)
    assert row.status == "IN_PROGRESS" and row.actual_bags == 0 and row.completion_time is None
    assert db_session.get(LabourGang, crew["gang_id"]).availability_status == "ENGAGED"
    assert db_session.query(HandlingTransaction).count() == db_session.query(PhysicalMovement).count() == 0
    assert db_session.query(AuditLog).filter_by(action="ISSUE_GANG_WORK_RECORDED").count() == 0


def test_issue_completion_rejects_other_work_and_previously_completed_loading(client, seeded_env, db_session):
    issue, crew, assignment, path, values = issue_setup(client, seeded_env)
    field = seeded_env["field_headers"]
    other = client.post(path, headers=field, json={**values, "activity_type_id": seeded_env["activities"]["PILLING"]})
    assert other.status_code == 201
    data = {"actual_bags": 100, "work_date": date.today().isoformat()}
    assert client.post(work_path(other.json()["created_assignment_ids"][0]), headers=field, json=data).status_code == 400
    assert client.post(f'/api/v1/operations/allocations/{assignment}/receipt-work', headers=field, json=data).status_code == 400
    assert client.patch(f'/api/v1/operations/allocations/{assignment}', headers=field,
        json={"status": "CANCELLED", "reason": "Unused test allotment"}).status_code == 200
    assert client.post(work_path(assignment), headers=field, json=data).status_code == 409
    legacy = client.post(f'/api/v1/operations/{issue["id"]}/issue-loads', headers=field, json=crew)
    assert legacy.status_code == 201
    old = db_session.query(GangAssignment).filter_by(status="COMPLETED").one()
    assert client.post(work_path(old.id), headers=field, json={**data, "actual_bags": crew["bags_loaded"]}).status_code == 409
    assert db_session.query(HandlingTransaction).count() == db_session.query(PhysicalMovement).count() == 1
