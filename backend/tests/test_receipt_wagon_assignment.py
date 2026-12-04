from datetime import date

from app.models import GangAssignment, HandlingTransaction, PhysicalMovement


def test_receipt_assigns_wagon_work_and_requires_truck_only_for_direct_loading(client, db_session, seeded_env):
    auth = seeded_env["field_headers"]
    contractor = seeded_env["contractor"]["id"]
    depot = seeded_env["depot"]["id"]
    commodity = seeded_env["commodity"]["id"]

    def operation(kind):
        result = client.post("/api/v1/operations", headers=seeded_env["admin_headers"], json={
            "operation_kind": kind,
            "operation_subtype": "RAILWAY_RECEIPT" if kind == "RECEIPT" else "RAILWAY_DISPATCH",
            "operation_date": date.today().isoformat(), "depot_id": depot, "contractor_id": contractor,
            "contract_id": seeded_env["contract"]["id"], "commodity_id": commodity, "expected_bags": 750,
        })
        assert result.status_code == 201
        return result.json()["id"]

    receipt = operation("RECEIPT")
    issue = operation("ISSUE")
    w = client.post("/api/v1/operations/wagons", headers=auth, json={
        "operation_id": receipt, "wagon_number": "RECEIPT-WAGON-01", "commodity_id": commodity, "expected_bags": 750,
    })
    assert w.status_code == 201
    wagon = w.json()["id"]
    g = client.post("/api/v1/labour/gangs", headers=auth, json={
        "gang_code": "RECEIPT-GANG", "gang_name": "Test receipt gang", "contractor_id": contractor,
        "assigned_depot_id": depot, "total_labour_count": 9,
    })
    assert g.status_code == 201
    gang = g.json()["id"]
    t = client.post("/api/v1/trucks", headers=auth, json={
        "registration_number": "GJ00QA2301", "contractor_id": contractor,
    })
    assert t.status_code == 201
    truck = t.json()["id"]
    endpoints = lambda op: f"/api/v1/operations/{op}/receipt-wagon-assignments"
    path = endpoints(receipt)
    activities = seeded_env["activities"]
    common = {"wagon_id": wagon, "gang_id": gang, "planned_bags": 150,
              "activity_type_id": activities["PILLING"]}
    assert client.post(path, json=common).status_code == 401
    assert client.post(endpoints(issue), headers=auth, json=common).status_code == 400
    assert client.post(path, headers=auth, json={**common, "planned_bags": 0}).status_code == 422
    assert client.post(path, headers=auth, json={**common, "wagon_id": 2147483647}).status_code == 400
    assert client.post(path, headers=auth, json={**common, "truck_id": truck}).status_code == 400
    direct = {**common, "activity_type_id": activities["DIRECT_WAGON_TO_TRUCK"]}
    assert client.post(path, headers=auth, json=direct).status_code == 400
    for data in (common, {**common, "activity_type_id": activities["DE_PILLING"]}, {**direct, "truck_id": truck}):
        out = client.post(path, headers=auth, json=data)
        assert out.status_code == 201, out.text
    assert client.post(path, headers=auth, json=common).status_code == 409
    rows = db_session.query(GangAssignment).filter_by(operation_id=receipt).all()
    assert len(rows) == 3 and all(a.wagon_id == wagon and a.gang_id == gang for a in rows)
    assert {a.truck_id for a in rows} == {None, truck}
    assert all(a.planned_bags == 150 and a.actual_bags == 0 for a in rows)
    assert db_session.query(HandlingTransaction).filter_by(operation_id=receipt).count() == 0
    assert db_session.query(PhysicalMovement).filter_by(operation_id=receipt).count() == 0
    monitor = client.get(f"/api/v1/operations/{receipt}/live-monitor", headers=auth)
    assert monitor.status_code == 200 and len(monitor.json()) == 3
