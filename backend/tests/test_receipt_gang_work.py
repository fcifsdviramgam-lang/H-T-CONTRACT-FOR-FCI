from datetime import date, timedelta

import pytest

from app.models import AuditLog, GangAssignment, HandlingTransaction, LabourGang, Operation, PhysicalMovement, User
from tests.test_daily_issue import resources
from tests.test_receipt_dispatch_sheet import payload


def setup_work(client, env):
    admin, field = env["admin_headers"], env["field_headers"]
    details = payload(env)
    result = client.post("/api/v1/operations", headers=admin, json=details)
    assert result.status_code == 201, result.text
    op = result.json()
    wagon = client.post("/api/v1/operations/wagons", headers=field, json={
        "operation_id": op["id"], "wagon_number": "GANG-WORK-W01", "commodity_id": details["commodity_id"], "expected_bags": 200,
    }).json()
    crew = resources(client, env)

    def allot(code, bags=100):
        values = {"wagon_id": wagon["id"], "gang_id": crew["gang_id"],
                  "activity_type_id": env["activities"][code], "planned_bags": bags}
        if code in ("DIRECT_WAGON_TO_TRUCK", "PLATFORM_TO_TRUCK", "TRUCK_UNLOADING_DEPOT", "TRANSPORTATION"):
            values["truck_id"] = crew["truck_id"]
        assigned = client.post(f'/api/v1/operations/{op["id"]}/receipt-wagon-assignments', headers=field, json=values)
        assert assigned.status_code == 201, assigned.text
        return assigned.json()["created_assignment_ids"][0]

    return op, wagon, crew, allot


def done_path(assignment_id):
    return f"/api/v1/operations/allocations/{assignment_id}/receipt-work"


def test_receipt_allots_all_receipt_work_types_without_recording_actual_stock(client, seeded_env, db_session):
    op, wagon, crew, allot = setup_work(client, seeded_env)
    for code in ("WAGON_UNLOADING", "WAGON_TO_PLATFORM_PILLING", "PLATFORM_TO_TRUCK", "TRUCK_UNLOADING_DEPOT", "STACKING_GODOWN", "RESTACKING"):
        allot(code, 60)
    assert db_session.query(GangAssignment).count() == 6
    assert all(row.wagon_id == wagon["id"] and row.planned_bags == 60 and row.actual_bags == 0 for row in db_session.query(GangAssignment))
    assert db_session.query(HandlingTransaction).count() == db_session.query(PhysicalMovement).count() == 0
    rows = client.get(f'/api/v1/operations/{op["id"]}/live-monitor', headers=seeded_env["field_headers"]).json()
    assert {row["activity_code"] for row in rows} >= {"WAGON_UNLOADING", "STACKING_GODOWN", "PLATFORM_TO_TRUCK"}


def test_receipt_work_records_actual_handling_and_optional_stock_once(client, seeded_env, db_session):
    op, wagon, crew, allot = setup_work(client, seeded_env)
    field = seeded_env["field_headers"]
    internal, direct = allot("PILLING"), allot("DIRECT_WAGON_TO_TRUCK")
    internal_data = {"actual_bags": 90, "work_date": date.today().isoformat(), "remarks": "Work completed"}
    saved = client.post(done_path(internal), headers=field, json=internal_data)
    assert saved.status_code == 201, saved.text
    assert db_session.query(PhysicalMovement).count() == 0
    assert db_session.get(LabourGang, crew["gang_id"]).availability_status == "ENGAGED"
    assert db_session.query(HandlingTransaction).one().actual_bags == 90
    assert db_session.query(HandlingTransaction).one().approval_status == "SUBMITTED"
    physical_data = {"actual_bags": 100, "work_date": date.today().isoformat(), "record_physical_movement": True}
    result = client.post(done_path(direct), headers=field, json=physical_data)
    assert result.status_code == 201, result.text
    assert db_session.query(PhysicalMovement).one().physical_bags == 100
    assert db_session.get(Operation, op["id"]).actual_physical_bags == 100
    assert db_session.get(LabourGang, crew["gang_id"]).availability_status == "AVAILABLE"
    assert db_session.get(GangAssignment, internal).actual_bags == 90
    assert db_session.get(GangAssignment, direct).status == "COMPLETED"
    for assignment, data in ((internal, internal_data), (direct, physical_data)):
        replay = client.post(done_path(assignment), headers=field, json=data)
        assert replay.status_code == 201 and replay.json()["deduplicated"]
    assert client.post(done_path(direct), headers=field, json={**physical_data, "actual_bags": 99}).status_code == 409
    assert client.patch(f"/api/v1/operations/allocations/{direct}", headers=field,
        json={"status": "IN_PROGRESS", "actual_bags": 99}).status_code == 409
    assert db_session.query(HandlingTransaction).count() == 2 and db_session.query(PhysicalMovement).count() == 1
    assert db_session.query(AuditLog).filter_by(action="RECEIPT_GANG_WORK_RECORDED").count() == 2
    assert client.post(f'/api/v1/operations/{op["id"]}/workflow', headers=seeded_env["admin_headers"], json={"action": "APPROVED"}).status_code == 200
    assert client.post(done_path(direct), headers=field, json=physical_data).json()["deduplicated"]
    correction = client.post(f'/api/v1/operations/transactions/{saved.json()["id"]}/authorize-correction',
        headers=seeded_env["admin_headers"], json={"actual_bags": 85, "reason": "Corrected actual gang handling count"})
    assert correction.status_code == 200, correction.text
    monitor = client.get(f'/api/v1/operations/{op["id"]}/live-monitor', headers=field).json()
    corrected = next(row for row in monitor if row["id"] == internal)
    assert corrected["actual_bags"] == 85 and corrected["balance_bags"] == 15


def test_receipt_work_checks_quantities_dates_permissions_and_locked_operations(client, seeded_env, db_session):
    op, wagon, crew, allot = setup_work(client, seeded_env)
    assignment = allot("PILLING")
    target, field = done_path(assignment), seeded_env["field_headers"]
    data = {"actual_bags": 50, "work_date": date.today().isoformat()}
    assert client.post(target, json=data).status_code == 401
    for value in (0, -1, 1.5, "50", True):
        assert client.post(target, headers=field, json={**data, "actual_bags": value}).status_code == 422
    for day in (date.today() - timedelta(days=1), date.today() + timedelta(days=1)):
        assert client.post(target, headers=field, json={**data, "work_date": day.isoformat()}).status_code == 400
    assert client.post(target, headers=field, json={**data, "record_physical_movement": True}).status_code == 400
    user = db_session.get(User, seeded_env["field_user"]["id"])
    user.module_permissions = ["issue"]
    db_session.commit()
    assert client.post(target, headers=field, json=data).status_code == 403
    user.module_permissions = ["receipt"]
    original_creator = db_session.get(Operation, op["id"]).created_by_id
    db_session.get(Operation, op["id"]).created_by_id = user.id
    db_session.commit(); db_session.expire_all()
    assert client.post(target, headers=field, json=data).status_code == 403
    db_session.get(Operation, op["id"]).created_by_id = original_creator
    db_session.commit(); db_session.expire_all()
    assert client.post(f'/api/v1/operations/{op["id"]}/workflow', headers=seeded_env["admin_headers"], json={"action": "APPROVED"}).status_code == 409
    # A historically locked operation may still contain unfinished allotments.
    db_session.get(Operation, op["id"]).is_locked = True
    db_session.commit()
    assert client.post(target, headers=field, json=data).status_code == 403
    assert client.patch(f"/api/v1/operations/allocations/{assignment}", headers=field, json={"actual_bags": 50, "status": "COMPLETED"}).status_code == 403
    assert db_session.query(HandlingTransaction).count() == db_session.query(PhysicalMovement).count() == 0


def test_receipt_work_rolls_back_assignment_gang_and_audit_if_handling_save_fails(client, seeded_env, db_session, monkeypatch):
    import app.routers.receipt_work as receipt_work
    op, wagon, crew, allot = setup_work(client, seeded_env)
    assignment = allot("WAGON_UNLOADING")
    def fail(*args, **kwargs):
        raise RuntimeError("Simulated work save failure")
    monkeypatch.setattr(receipt_work, "create_handling_transaction", fail)
    with pytest.raises(RuntimeError, match="Simulated work save failure"):
        client.post(done_path(assignment), headers=seeded_env["field_headers"], json={
            "actual_bags": 100, "work_date": date.today().isoformat(), "record_physical_movement": True})
    assignment = db_session.get(GangAssignment, assignment)
    assert assignment.status == "IN_PROGRESS" and assignment.actual_bags == 0 and assignment.completion_time is None
    assert db_session.get(LabourGang, crew["gang_id"]).availability_status == "ENGAGED"
    assert db_session.query(HandlingTransaction).count() == db_session.query(PhysicalMovement).count() == 0
    assert db_session.query(AuditLog).filter_by(action="RECEIPT_GANG_WORK_RECORDED").count() == 0


def test_legacy_completed_assignment_cannot_post_the_same_work_again(client, seeded_env, db_session):
    op, wagon, crew, allot = setup_work(client, seeded_env)
    assignment = allot("PILLING")
    field = seeded_env["field_headers"]
    result = client.patch(f"/api/v1/operations/allocations/{assignment}", headers=field,
        json={"actual_bags": 100, "status": "COMPLETED"})
    assert result.status_code == 200
    assert client.post(done_path(assignment), headers=field, json={"actual_bags": 100, "work_date": date.today().isoformat()}).status_code == 409
    assert db_session.query(HandlingTransaction).count() == 0
