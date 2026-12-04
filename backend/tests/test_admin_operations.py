"""Administrator creates movements; assigned field users record the work."""
from app.models import GangAssignment, HandlingTransaction, Operation, RailwayWagon, TruckTrip
from tests.test_daily_issue import day_payload, resources
from tests.test_receipt_dispatch_sheet import payload, post_receipt, sheet


def test_field_cannot_create_any_movement_including_replays(client, seeded_env, db_session):
    admin, field = seeded_env["admin_headers"], seeded_env["field_headers"]
    details = payload(seeded_env)
    content = sheet([("ADMIN-W01", 100, 5)])
    daily = day_payload(seeded_env)

    def denied_requests():
        for kind, subtype in (("RECEIPT", "RAILWAY_RECEIPT"), ("ISSUE", "ROAD_DISPATCH")):
            response = client.post("/api/v1/operations", headers=field,
                json={**details, "operation_kind": kind, "operation_subtype": subtype})
            assert response.status_code == 403, response.text
        assert client.post("/api/v1/operations/daily-issue", headers=field, json=daily).status_code == 403
        assert post_receipt(client, field, details, content).status_code == 403

    denied_requests()
    assert db_session.query(Operation).count() == 0
    receipt = post_receipt(client, admin, details, content)
    issue = client.post("/api/v1/operations/daily-issue", headers=admin, json=daily)
    assert receipt.status_code == issue.status_code == 201
    denied_requests()  # Idempotency shortcuts cannot bypass the role restriction.
    assert db_session.query(Operation).count() == 2
    listed = client.get("/api/v1/operations", headers=field).json()
    assert {row["id"] for row in listed} == {receipt.json()["id"], issue.json()["id"]}
    assert client.get(f'/api/v1/operations/{receipt.json()["id"]}', headers=field).status_code == 200


def test_field_cannot_work_on_legacy_field_created_operations(client, seeded_env, db_session):
    admin, field = seeded_env["admin_headers"], seeded_env["field_headers"]
    details = payload(seeded_env)
    op = post_receipt(client, admin, details, sheet([("LEGACY-W01", 100, 5)])).json()
    base = f'/api/v1/operations/{op["id"]}'
    wagon = client.get(base + "/wagons", headers=field).json()[0]
    load = resources(client, seeded_env)
    activity = seeded_env["activities"]["PILLING"]
    handling = {"operation_id": op["id"], "transaction_date": details["operation_date"],
        "source_location": "Siding", "destination_location": "Godown", "activity_type_id": activity,
        "actual_bags": 6}
    txn = client.post("/api/v1/operations/transactions", headers=field, json=handling)
    assert txn.status_code == 201
    assignment = {"operation_id": op["id"], "gang_id": load["gang_id"], "activity_type_id": activity, "planned_bags": 10}
    allocation = client.post("/api/v1/operations/allocations", headers=field, json=assignment)
    assert allocation.status_code == 201, allocation.text
    trip_payload = {"operation_id": op["id"], "trip_date": details["operation_date"], "truck_id": load["truck_id"],
        "commodity_id": details["commodity_id"], "source_location": "Siding", "destination_location": "Godown"}
    trip = client.post("/api/v1/trucks/trips", headers=field, json=trip_payload)
    assert trip.status_code == 201

    # Simulate an operation saved by a field user before this restriction existed.
    db_session.get(Operation, op["id"]).created_by_id = seeded_env["field_user"]["id"]
    db_session.commit()
    db_session.expire_all()
    assert client.get("/api/v1/operations", headers=field).json() == []
    assert client.get("/api/v1/trucks/trips", headers=field).json() == []
    assert client.get("/api/v1/trucks/reconciliation", headers=field).json() == []
    for suffix in ("", "/wagons", "/live-monitor", "/transactions", "/wagons/import-template"):
        assert client.get(base + suffix, headers=field).status_code == 403, suffix
    requests = [
        ("POST", "/api/v1/operations/wagons", {"operation_id": op["id"], "wagon_number": "NEW-W02", "commodity_id": details["commodity_id"], "expected_bags": 5}),
        ("PATCH", f'/api/v1/operations/wagons/{wagon["id"]}', {"expected_version": wagon["version"], "actual_bags": 999}),
        ("POST", "/api/v1/operations/allocations", assignment),
        ("PATCH", f'/api/v1/operations/allocations/{db_session.query(GangAssignment).one().id}', {"actual_bags": 999}),
        ("POST", base + "/receipt-wagon-assignments", {"wagon_id": wagon["id"], "gang_id": load["gang_id"], "activity_type_id": activity, "planned_bags": 10}),
        ("POST", base + "/issue-truck-assignments", {"gang_id": load["gang_id"], "truck_id": load["truck_id"], "activity_type_id": activity, "planned_bags": 10}),
        ("POST", base + "/issue-loads", load),
        ("POST", "/api/v1/operations/transactions", handling),
        ("PATCH", f'/api/v1/operations/transactions/{txn.json()["id"]}', {"actual_bags": 999}),
        ("POST", "/api/v1/trucks/trips", trip_payload),
        ("PATCH", f'/api/v1/trucks/trips/{trip.json()["id"]}', {"bags_loaded": 999}),
        ("POST", base + "/workflow", {"action": "SUBMITTED"}),
    ]
    for method, path, body in requests:
        response = client.request(method, path, headers=field, json=body)
        assert response.status_code == 403, (path, response.text)
    assert client.post(base + "/wagons/import-excel", headers=field,
        files={"file": ("sheet.xlsx", sheet([("NEW-W02", 5, 0.25)]))}).status_code == 403
    assert client.get(f'/api/v1/operations/transactions/{txn.json()["id"]}/revisions', headers=field).status_code == 403
    assert db_session.query(RailwayWagon).one().expected_bags == 100
    assert db_session.query(HandlingTransaction).one().actual_bags == 6
    assert db_session.query(GangAssignment).one().actual_bags == 0
    assert db_session.query(TruckTrip).one().bags_loaded == 0
    # Historical records remain available to administrators.
    assert client.get(base, headers=admin).status_code == 200
    assert len(client.get("/api/v1/operations", headers=admin).json()) == 1

    # A permitted parent ID cannot conceal a link to a restricted operation.
    allowed = client.post("/api/v1/operations/daily-issue", headers=admin, json=day_payload(seeded_env)).json()
    foreign_wagon = {"wagon_id": wagon["id"], "operation_id": allowed["id"]}
    assert client.post("/api/v1/operations/transactions", headers=field, json={**handling, **foreign_wagon}).status_code == 400
    assert client.post("/api/v1/operations/allocations", headers=field,
        json={**assignment, "operation_id": allowed["id"], "wagon_ids": [wagon["id"]]}).status_code == 400
    assert client.post("/api/v1/trucks/trips", headers=field, json={**trip_payload, **foreign_wagon}).status_code == 400
    assert client.post("/api/v1/operations/wagons", headers=field, json={"operation_id": allowed["id"],
        "rake_id": op["rakes"][0]["id"], "wagon_number": "NEW-W03", "commodity_id": details["commodity_id"], "expected_bags": 5}).status_code == 400
    assert client.post("/api/v1/operations/transactions", headers=field,
        json={**handling, "operation_id": allowed["id"], "truck_trip_id": trip.json()["id"]}).status_code == 400
    assert db_session.query(RailwayWagon).count() == db_session.query(HandlingTransaction).count() == db_session.query(TruckTrip).count() == 1


def test_admin_created_operation_still_requires_assigned_depot(client, seeded_env, db_session):
    op = client.post("/api/v1/operations/daily-issue", headers=seeded_env["admin_headers"], json=day_payload(seeded_env)).json()
    field = seeded_env["field_headers"]
    # Removing the user's location must block both discovery and direct loading.
    from app.models import UserLocation
    db_session.query(UserLocation).filter_by(user_id=seeded_env["field_user"]["id"]).delete()
    db_session.commit()
    db_session.expire_all()
    assert client.get("/api/v1/operations", headers=field).json() == []
    assert client.get(f'/api/v1/operations/{op["id"]}', headers=field).status_code == 403
    assert client.post(f'/api/v1/operations/{op["id"]}/issue-loads', headers=field,
        json={"gang_id": 1, "truck_id": 1, "bags_loaded": 10, "idempotency_key": "out-of-scope-load"}).status_code == 403


def test_admin_can_create_a_day_already_used_by_a_legacy_field_movement(client, seeded_env, db_session):
    path = "/api/v1/operations/daily-issue"
    details = day_payload(seeded_env)
    admin, field = seeded_env["admin_headers"], seeded_env["field_headers"]
    old = client.post(path, headers=admin, json=details).json()
    db_session.get(Operation, old["id"]).created_by_id = seeded_env["field_user"]["id"]
    db_session.commit()
    db_session.expire_all()
    new = client.post(path, headers=admin, json=details)
    assert new.status_code == 201 and new.json()["id"] != old["id"]
    retry = client.post(path, headers=admin, json=details)
    assert retry.status_code == 200 and retry.json()["id"] == new.json()["id"]
    assert db_session.get(Operation, old["id"]).created_by_id == seeded_env["field_user"]["id"]
    assert db_session.query(Operation).count() == 2
    assert [row["id"] for row in client.get("/api/v1/operations", headers=field).json()] == [new.json()["id"]]
