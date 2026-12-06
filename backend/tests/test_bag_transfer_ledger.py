from datetime import date


def test_wagon_platform_truck_ledger_counts_unique_bags_and_blocks_overdraw(client, seeded_env, db_session):
    admin = seeded_env["admin_headers"]
    field = seeded_env["field_headers"]
    op = client.post("/api/v1/operations", headers=admin, json={
        "operation_kind": "RECEIPT", "operation_subtype": "RAILWAY_RECEIPT",
        "operation_date": date.today().isoformat(), "depot_id": seeded_env["depot"]["id"],
        "contractor_id": seeded_env["contractor"]["id"], "contract_id": seeded_env["contract"]["id"],
        "commodity_id": seeded_env["commodity"]["id"], "expected_bags": 1200,
    })
    assert op.status_code == 201, op.text
    wagon = client.post("/api/v1/operations/wagons", headers=field, json={
        "operation_id": op.json()["id"], "wagon_number": "WAGON-LEDGER-1",
        "commodity_id": seeded_env["commodity"]["id"], "expected_bags": 1200,
    })
    assert wagon.status_code == 201, wagon.text
    wagon_id = wagon.json()["id"]
    truck = client.post("/api/v1/trucks", headers=field, json={
        "registration_number": "GJ01LEDGER1", "contractor_id": seeded_env["contractor"]["id"],
    })
    assert truck.status_code == 201, truck.text
    truck_id = truck.json()["id"]

    base = {
        "operation_id": op.json()["id"], "transaction_date": date.today().isoformat(),
        "wagon_id": wagon_id, "activity_type_id": seeded_env["activities"]["DIRECT_WAGON_TO_TRUCK"],
    }

    def transfer(key, source, destination, bags, truck_selected=True):
        activity_code = {
            ("WAGON", "TRUCK"): "DIRECT_WAGON_TO_TRUCK",
            ("WAGON", "PLATFORM"): "WAGON_TO_PLATFORM_PILLING",
            ("PLATFORM", "TRUCK"): "PLATFORM_TO_TRUCK",
        }[(source, destination)]
        return client.post("/api/v1/operations/transactions", headers=field, json={
            **base, "activity_type_id": seeded_env["activities"][activity_code],
            "source_location": source, "destination_location": destination,
            "movement_source": source, "movement_destination": destination,
            "truck_id": truck_id if truck_selected else None,
            "actual_bags": bags, "idempotency_key": key,
        })

    direct = transfer("ledger-direct-800", "WAGON", "TRUCK", 800)
    assert direct.status_code == 201, direct.text
    replay = transfer("ledger-direct-800", "WAGON", "TRUCK", 800)
    assert replay.status_code == 201 and replay.json()["deduplicated"] is True
    platform = transfer("ledger-platform-400", "WAGON", "PLATFORM", 400, False)
    assert platform.status_code == 201, platform.text
    platform_truck = transfer("ledger-platform-truck-400", "PLATFORM", "TRUCK", 400)
    assert platform_truck.status_code == 201, platform_truck.text

    summary = client.get(f"/api/v1/operations/wagons/{wagon_id}/bag-ledger", headers=field)
    assert summary.status_code == 200, summary.text
    assert {k: summary.json()[k] for k in (
        "unique_bags_moved_from_wagon", "direct_to_truck_bags", "wagon_to_platform_bags",
        "platform_to_truck_bags", "planned_wagon_balance_bags", "platform_balance_bags", "truck_received_bags",
    )} == {
        "unique_bags_moved_from_wagon": 1200, "direct_to_truck_bags": 800,
        "wagon_to_platform_bags": 400, "platform_to_truck_bags": 400,
        "planned_wagon_balance_bags": 0, "platform_balance_bags": 0, "truck_received_bags": 1200,
    }
    assert len(summary.json()["transfers"]) == 3
    assert transfer("ledger-overdraw", "WAGON", "TRUCK", 1).status_code == 409
    assert transfer("ledger-platform-overdraw", "PLATFORM", "TRUCK", 1).status_code == 409
    assert transfer("ledger-direct-800", "WAGON", "TRUCK", 700).status_code == 409
    legacy_boundary = client.post("/api/v1/operations/transactions", headers=field, json={
        **base, "source_location": "WAGON", "destination_location": "TRUCK",
        "truck_id": truck_id, "actual_bags": 1, "record_physical_movement": False,
        "idempotency_key": "legacy-after-ledger",
    })
    assert legacy_boundary.status_code == 409
    assert client.patch(f"/api/v1/operations/transactions/{direct.json()['id']}", headers=field,
                        json={"expected_version": 1, "actual_bags": 801}).status_code == 409
    db_session.rollback()
    reconciliation = client.get(f"/api/v1/operations/wagons/{wagon_id}/reconcile", headers=field)
    assert reconciliation.status_code == 200, reconciliation.text
    assert reconciliation.json()["actual_physical_bags"] == 1200
    assert reconciliation.json()["total_handling_activity_volume_bags"] == 1600
    assert reconciliation.json()["total_truck_loaded_bags"] == 1200
    assert reconciliation.json()["wagon_vs_truck_discrepancy"] == 0
    assert reconciliation.json()["truck_load_source"] == "BAG_LEDGER"

    blocked = client.post(f"/api/v1/operations/transactions/{platform.json()['id']}/verify", headers=admin,
                          json={"action": "CANCELLED", "remarks": "Wrong platform quantity"})
    assert blocked.status_code == 409
    db_session.rollback()
    reversed_out = client.post(f"/api/v1/operations/transactions/{platform_truck.json()['id']}/verify", headers=admin,
                               json={"action": "CANCELLED", "remarks": "Wrong platform quantity"})
    assert reversed_out.status_code == 200, reversed_out.text
    reversed_in = client.post(f"/api/v1/operations/transactions/{platform.json()['id']}/verify", headers=admin,
                              json={"action": "CANCELLED", "remarks": "Wrong platform quantity"})
    assert reversed_in.status_code == 200, reversed_in.text
    after = client.get(f"/api/v1/operations/wagons/{wagon_id}/bag-ledger", headers=field).json()
    assert after["unique_bags_moved_from_wagon"] == 800
    assert after["platform_balance_bags"] == 0
    assert after["planned_wagon_balance_bags"] == 400
    assert len(after["transfers"]) == 3  # reversed records remain in the audit trail
