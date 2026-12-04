from datetime import date
from decimal import Decimal

from app.models import AuditLog, Bill, BillWorkslipLink, GangAssignment, HandlingTransaction, LabourGang, Operation, Payment, PhysicalMovement
from tests.test_issue_allotment_work import issue_setup, work_path
from tests.test_workslip_photo_bill import seed_workslip


def test_unfinished_work_must_finish_or_be_cancelled_before_approval(client, seeded_env, db_session):
    op, crew, assignment, path, values = issue_setup(client, seeded_env)
    field, admin = seeded_env["field_headers"], seeded_env["admin_headers"]
    workflow = f'/api/v1/operations/{op["id"]}/workflow'
    assert client.post(workflow, headers=field, json={"action": "SUBMITTED"}).status_code == 409
    assert client.post(workflow, headers=admin, json={"action": "APPROVED"}).status_code == 409
    cancel = f'/api/v1/operations/allocations/{assignment}/cancel'
    assert client.post(cancel, headers=field, json={"reason": "     "}).status_code == 422
    saved = client.post(cancel, headers=field, json={"reason": "Truck changed before loading"})
    assert saved.status_code == 200 and saved.json()["status"] == "CANCELLED"
    assert client.post(cancel, headers=field, json={"reason": "Truck changed before loading"}).json()["deduplicated"]
    assert db_session.query(AuditLog).filter_by(action="GANG_ALLOTMENT_CANCELLED").count() == 1
    assert db_session.get(LabourGang, crew["gang_id"]).availability_status == "AVAILABLE"
    assert db_session.query(HandlingTransaction).count() == db_session.query(PhysicalMovement).count() == 0
    assert client.patch(f'/api/v1/operations/allocations/{assignment}', headers=field, json={"status": "IN_PROGRESS"}).status_code == 409
    assert client.post(workflow, headers=field, json={"action": "some-invalid-status"}).status_code == 400
    assert client.post(workflow, headers=admin, json={"action": "APPROVED"}).status_code == 200


def test_recorded_allotment_cannot_be_cancelled_and_inactive_gang_stays_inactive(client, seeded_env, db_session):
    op, crew, assignment, path, values = issue_setup(client, seeded_env)
    gang = db_session.get(LabourGang, crew["gang_id"])
    gang.is_active = False; gang.availability_status = "INACTIVE"; db_session.commit()
    response = client.post(work_path(assignment), headers=seeded_env["field_headers"], json={"actual_bags": 110, "work_date": date.today().isoformat()})
    assert response.status_code == 201
    assert db_session.get(LabourGang, gang.id).availability_status == "INACTIVE"
    assert client.post(f'/api/v1/operations/allocations/{assignment}/cancel', headers=seeded_env["field_headers"], json={"reason": "Attempt to discard recorded work"}).status_code == 409
    assert db_session.query(PhysicalMovement).one().physical_bags == 110


def test_module_permissions_apply_to_generic_work_and_trips_use_truck_permission(client, seeded_env, db_session):
    from app.models import User
    op, crew, assignment, path, values = issue_setup(client, seeded_env)
    user = db_session.get(User, seeded_env["field_user"]["id"])
    user.module_permissions = ["truck"]; db_session.commit()
    actual = {"operation_id": op["id"], "transaction_date": date.today().isoformat(), "source_location": "Depot",
        "destination_location": "Truck", "activity_type_id": values["activity_type_id"], "actual_bags": 10}
    assert client.post("/api/v1/operations/transactions", headers=seeded_env["field_headers"], json=actual).status_code == 403
    assert client.post(f'/api/v1/operations/allocations/{assignment}/cancel', headers=seeded_env["field_headers"], json={"reason": "No module permission"}).status_code == 403
    trip = {"operation_id": op["id"], "trip_date": date.today().isoformat(), "truck_id": crew["truck_id"],
        "commodity_id": seeded_env["commodity"]["id"], "source_location": "Depot", "destination_location": "Destination"}
    response = client.post("/api/v1/trucks/trips", headers=seeded_env["field_headers"], json=trip)
    assert response.status_code == 201, response.text
    user.module_permissions = ["issue"]; db_session.commit()
    assert client.patch(f'/api/v1/trucks/trips/{response.json()["id"]}', headers=seeded_env["field_headers"], json={"bags_loaded": 20}).status_code == 403


def test_active_trips_block_closure_and_locked_operations_block_trip_changes(client, seeded_env, db_session):
    op, crew, assignment, path, values = issue_setup(client, seeded_env)
    field, admin = seeded_env["field_headers"], seeded_env["admin_headers"]
    client.post(f'/api/v1/operations/allocations/{assignment}/cancel', headers=field, json={"reason": "Unused planned loading"})
    trip = {"operation_id": op["id"], "trip_date": date.today().isoformat(), "truck_id": crew["truck_id"],
        "commodity_id": seeded_env["commodity"]["id"], "source_location": "Depot", "destination_location": "Destination", "gross_weight_mt": "10", "tare_weight_mt": "2"}
    response = client.post("/api/v1/trucks/trips", headers=field, json=trip)
    assert response.status_code == 201
    target = f'/api/v1/trucks/trips/{response.json()["id"]}'
    assert client.patch(target, headers=field, json={"tare_weight_mt": "11"}).status_code == 400
    assert client.patch(target, headers=field, json={"net_weight_mt": "-1"}).status_code == 422
    workflow = f'/api/v1/operations/{op["id"]}/workflow'
    assert client.post(workflow, headers=admin, json={"action": "APPROVED"}).status_code == 409
    assert client.get(f'/api/v1/operations/{op["id"]}', headers=field).json()["unfinished_work"]["truck_trips"] == 1
    assert client.patch(target, headers=field, json={"status": "TRIP_COMPLETED"}).status_code == 200
    assert client.post(workflow, headers=admin, json={"action": "APPROVED"}).status_code == 200
    assert client.patch(target, headers=field, json={"bags_loaded": 20}).status_code == 403
    assert client.post("/api/v1/trucks/trips", headers=field, json=trip).status_code == 403
    assert db_session.query(AuditLog).filter_by(action="TRUCK_TRIP_UPDATED").count() == 1


def test_handling_retry_keys_cannot_silently_save_different_work(client, seeded_env, db_session):
    op, crew, assignment, path, values = issue_setup(client, seeded_env)
    body = {"operation_id": op["id"], "transaction_date": date.today().isoformat(), "source_location": "Depot",
        "destination_location": "Truck", "activity_type_id": values["activity_type_id"], "actual_bags": 10,
        "record_physical_movement": True, "idempotency_key": "review-stable-request"}
    target = "/api/v1/operations/transactions"
    assert client.post(target, headers=seeded_env["field_headers"], json=body).status_code == 201
    assert client.post(target, headers=seeded_env["field_headers"], json=body).json()["deduplicated"]
    assert client.post(target, headers=seeded_env["field_headers"], json={**body, "actual_bags": 11}).status_code == 409
    assert client.post(target, headers=seeded_env["field_headers"], json={**body, "record_physical_movement": False}).status_code == 409
    assert db_session.query(HandlingTransaction).count() == db_session.query(PhysicalMovement).count() == 1


def test_generic_work_rejects_resources_from_other_contractors_depots_or_work_categories(client, seeded_env, db_session):
    from app.models import Truck
    op, crew, assignment, path, values = issue_setup(client, seeded_env)
    admin, field = seeded_env["admin_headers"], seeded_env["field_headers"]
    other = client.post("/api/v1/masters/contractors", headers=admin, json={"code": "OTHER", "name": "Other contractor"}).json()
    depot = client.post("/api/v1/masters/depots", headers=admin, json={"code": "OTHER", "name": "Other depot"}).json()
    godown = client.post("/api/v1/masters/godowns", headers=admin, json={"depot_id": depot["id"], "godown_number": "OTHER"}).json()
    gang, truck = db_session.get(LabourGang, crew["gang_id"]), db_session.get(Truck, crew["truck_id"])
    gang.contractor_id = truck.contractor_id = other["id"]; db_session.commit()
    body = {"operation_id": op["id"], "transaction_date": date.today().isoformat(), "source_location": "Depot",
        "destination_location": "Truck", "activity_type_id": values["activity_type_id"], "actual_bags": 10}
    for mismatched in ({"gang_id": gang.id}, {"truck_id": truck.id}, {"godown_id": godown["id"]},
                       {"activity_type_id": seeded_env["activities"]["WAGON_UNLOADING"]}):
        response = client.post("/api/v1/operations/transactions", headers=field, json={**body, **mismatched})
        assert response.status_code == 400, response.text
    assert db_session.query(HandlingTransaction).count() == 0


def make_bill(client, env):
    admin = env["admin_headers"]
    ws = seed_workslip(client, env)
    assert client.post(f'/api/v1/workslips/{ws["id"]}/status', headers=admin, json={"status": "APPROVED"}).status_code == 200
    body = {"bill_date": date.today().isoformat(), "contractor_id": env["contractor"]["id"], "contract_id": env["contract"]["id"],
        "depot_id": env["depot"]["id"], "billing_period_from": date.today().isoformat(), "billing_period_to": date.today().isoformat(), "workslip_ids": [ws["id"]]}
    bill = client.post("/api/v1/bills/generate", headers=admin, json=body)
    assert bill.status_code == 201, bill.text
    return bill.json(), ws, body


def test_bill_payment_status_and_retries_follow_the_payment_ledger(client, seeded_env, db_session):
    bill, ws, body = make_bill(client, seeded_env)
    admin = seeded_env["admin_headers"]
    status = f'/api/v1/bills/{bill["id"]}/status'
    assert client.post(status, headers=admin, json={"status": "PAID"}).status_code == 409
    assert client.post(status, headers=admin, json={"status": "APPROVED"}).status_code == 200
    payment = {"payment_date": date.today().isoformat(), "amount": "100.00", "payment_reference": "REVIEW-UTR-001"}
    path = f'/api/v1/bills/{bill["id"]}/payments'
    assert client.post(path, headers=admin, json=payment).status_code == 201
    duplicate = client.post(path, headers=admin, json=payment)
    assert duplicate.status_code == 201 and duplicate.json()["deduplicated"]
    assert Decimal(duplicate.json()["paid_amount"]) == Decimal("100.00")
    assert db_session.query(Payment).count() == 1
    assert client.post(path, headers=admin, json={**payment, "amount": "101.00"}).status_code == 409
    for state in ("CANCELLED", "RETURNED", "APPROVED", "PAID"):
        assert client.post(status, headers=admin, json={"status": state}).status_code == 409
    assert db_session.query(BillWorkslipLink).one().is_active
    assert db_session.get(Bill, bill["id"]).status == "PARTIALLY_PAID"


def test_cancelled_financial_records_cannot_be_reopened_for_duplicate_billing(client, seeded_env, db_session):
    bill, ws, body = make_bill(client, seeded_env)
    admin = seeded_env["admin_headers"]
    path = f'/api/v1/bills/{bill["id"]}/status'
    assert client.post(path, headers=admin, json={"status": "CANCELLED", "reason": "Prepare a corrected bill"}).status_code == 200
    assert client.post(path, headers=admin, json={"status": "APPROVED"}).status_code == 409
    ws_path = f'/api/v1/workslips/{ws["id"]}/status'
    assert client.post(ws_path, headers=admin, json={"status": "CANCELLED", "reason": "Replace original workslip"}).status_code == 200
    assert client.post(ws_path, headers=admin, json={"status": "APPROVED", "reason": "Attempt to reuse cancelled work"}).status_code == 409


def test_bill_generation_validates_selected_depot_and_period(client, seeded_env):
    bill, ws, body = make_bill(client, seeded_env)
    admin = seeded_env["admin_headers"]
    assert client.post("/api/v1/bills/generate", headers=admin, json={**body, "depot_id": 99999}).status_code == 400
    assert client.post("/api/v1/bills/generate", headers=admin, json={**body, "billing_period_from": "2099-01-01"}).status_code == 400
