from datetime import date

from app.models import GangAssignment, HandlingTransaction, Operation, PhysicalMovement, Truck


def test_field_user_assigns_road_and_rail_issue_work_and_records_actual_bags(client, db_session, seeded_env):
    auth = seeded_env["field_headers"]
    depot = seeded_env["depot"]["id"]
    contractor = seeded_env["contractor"]["id"]
    commodity = seeded_env["commodity"]["id"]
    activities = seeded_env["activities"]

    def operation(subtype, kind="ISSUE"):
        response = client.post("/api/v1/operations", headers=seeded_env["admin_headers"], json={
            "operation_kind": kind, "operation_subtype": subtype, "operation_date": date.today().isoformat(),
            "depot_id": depot, "contractor_id": contractor, "contract_id": seeded_env["contract"]["id"],
            "commodity_id": commodity, "expected_bags": 800,
        })
        assert response.status_code == 201, response.text
        return response.json()["id"]

    def wagon_for(op, number):
        result = client.post("/api/v1/operations/wagons", headers=auth, json={
            "operation_id": op, "wagon_number": number, "commodity_id": commodity, "expected_bags": 800,
        })
        assert result.status_code == 201, result.text
        return result.json()["id"]

    road = operation("ROAD_DISPATCH")
    rail = operation("RAILWAY_DISPATCH")
    receipt = operation("RAILWAY_RECEIPT", "RECEIPT")
    wagon = wagon_for(rail, "ISSUE-WAGON-01")
    wrong_wagon = wagon_for(receipt, "RECEIPT-WAGON-02")

    truck_res = client.post("/api/v1/trucks", headers=auth, json={
        "registration_number": "GJ00QA2320", "contractor_id": contractor,
    })
    assert truck_res.status_code == 201, truck_res.text
    truck = truck_res.json()["id"]
    gang_res = client.post("/api/v1/labour/gangs", headers=auth, json={
        "gang_code": "ISSUE-GANG", "gang_name": "Test issue gang", "contractor_id": contractor,
        "assigned_depot_id": depot, "total_labour_count": 8,
    })
    assert gang_res.status_code == 201, gang_res.text
    gang = gang_res.json()["id"]
    road_payload = {"truck_id": truck, "gang_id": gang, "planned_bags": 150,
                    "activity_type_id": activities["GODOWN_TO_TRUCK_LOADING"]}

    def assign(op, data=road_payload, headers=auth):
        return client.post(f"/api/v1/operations/{op}/issue-truck-assignments", headers=headers, json=data)

    assert assign(road, headers={}).status_code == 401
    assert assign(receipt).status_code == 400
    assert assign(road, {**road_payload, "planned_bags": 1.5}).status_code == 422
    assert assign(road, {**road_payload, "planned_bags": 0}).status_code == 422
    assert assign(road, {**road_payload, "activity_type_id": activities["DIRECT_WAGON_TO_TRUCK"]}).status_code == 400
    db_session.get(Truck, truck).status = "UNAVAILABLE"
    db_session.commit()
    assert assign(road).status_code == 400
    db_session.get(Truck, truck).status = "AVAILABLE"
    db_session.commit()
    response = assign(road)
    assert response.status_code == 201, response.text
    aid, = response.json()["created_assignment_ids"]
    assert assign(road).status_code == 409

    monitor = f"/api/v1/operations/{road}/live-monitor"
    rows = client.get(monitor, headers=auth).json()
    assert len(rows) == 1
    assert (rows[0]["truck_number"], rows[0]["gang_code"], rows[0]["planned_bags"], rows[0]["actual_bags"]) == (
        "GJ00QA2320", "ISSUE-GANG", 150, 0)
    patch = f"/api/v1/operations/allocations/{aid}"
    assert client.patch(patch, headers=auth, json={"status": "COMPLETED"}).status_code == 400
    assert client.patch(patch, headers=auth, json={"status": "COMPLETED", "actual_bags": 134.5}).status_code == 400
    done = client.patch(patch, headers=auth, json={"status": "COMPLETED", "actual_bags": 134})
    assert done.status_code == 200, done.text
    assert done.json()["gang_availability_status"] == "AVAILABLE"
    row, = client.get(monitor, headers=auth).json()
    assert (row["status"], row["planned_bags"], row["actual_bags"], row["balance_bags"]) == ("COMPLETED", 150, 134, 16)

    rail_payload = {**road_payload, "activity_type_id": activities["DIRECT_TRUCK_TO_WAGON"]}
    assert assign(rail, rail_payload).status_code == 400
    assert assign(rail, {**rail_payload, "wagon_id": wrong_wagon}).status_code == 400
    valid_rail = {**rail_payload, "wagon_id": wagon}
    db_session.get(Operation, rail).is_locked = True
    db_session.commit()
    assert assign(rail, valid_rail).status_code == 403
    db_session.get(Operation, rail).is_locked = False
    db_session.commit()
    response = assign(rail, valid_rail)
    assert response.status_code == 201, response.text
    rail_aid, = response.json()["created_assignment_ids"]
    assert db_session.get(GangAssignment, rail_aid).wagon_id == wagon
    for model in (HandlingTransaction, PhysicalMovement):
        assert db_session.query(model).filter(model.operation_id.in_([rail, road])).count() == 0
