from datetime import date


def test_configured_truck_capacity_blocks_excess_load_and_dispatch_without_weight(client, seeded_env, db_session):
    admin = seeded_env["admin_headers"]
    field = seeded_env["field_headers"]
    op = client.post("/api/v1/operations", headers=admin, json={
        "operation_kind": "ISSUE", "operation_subtype": "ROAD_DISPATCH",
        "operation_date": date.today().isoformat(),
        "depot_id": seeded_env["depot"]["id"],
        "contractor_id": seeded_env["contractor"]["id"],
        "contract_id": seeded_env["contract"]["id"],
        "commodity_id": seeded_env["commodity"]["id"], "expected_bags": 100,
    })
    assert op.status_code == 201, op.text
    truck = client.post("/api/v1/trucks", headers=field, json={
        "registration_number": "GJ01CAP001", "contractor_id": seeded_env["contractor"]["id"],
        "capacity_bags": 100, "capacity_mt": "5.000",
    })
    assert truck.status_code == 201, truck.text
    trip = {
        "trip_date": date.today().isoformat(), "truck_id": truck.json()["id"],
        "operation_id": op.json()["id"], "commodity_id": seeded_env["commodity"]["id"],
        "source_location": "Godown", "destination_location": "Rail siding",
        "bags_loaded": 100,
    }
    too_many_bags = client.post("/api/v1/trucks/trips", headers=field, json={**trip, "bags_loaded": 101})
    assert too_many_bags.status_code == 400
    assert "bag capacity" in too_many_bags.text
    too_heavy = client.post("/api/v1/trucks/trips", headers=field, json={**trip, "net_weight_mt": "5.100"})
    assert too_heavy.status_code == 400
    assert "MT capacity" in too_heavy.text
    no_dispatch_weight = client.post("/api/v1/trucks/trips", headers=field, json={**trip, "status": "IN_TRANSIT"})
    assert no_dispatch_weight.status_code == 400
    assert "net load weight" in no_dispatch_weight.text

    created = client.post("/api/v1/trucks/trips", headers=field, json=trip)
    assert created.status_code == 201, created.text
    trip_id = created.json()["id"]
    rejected = client.patch(f"/api/v1/trucks/trips/{trip_id}", headers=field, json={"bags_loaded": 101})
    assert rejected.status_code == 400
    db_session.rollback()  # This fixture shares one session across requests.
    rejected = client.patch(f"/api/v1/trucks/trips/{trip_id}", headers=field, json={"net_weight_mt": "5.100"})
    assert rejected.status_code == 400
    db_session.rollback()
    rejected = client.patch(f"/api/v1/trucks/trips/{trip_id}", headers=field, json={"status": "IN_TRANSIT"})
    assert rejected.status_code == 400
    db_session.rollback()
    accepted = client.patch(f"/api/v1/trucks/trips/{trip_id}", headers=field, json={
        "net_weight_mt": "5.000", "status": "IN_TRANSIT",
    })
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["net_weight_mt"] == "5.0000"
