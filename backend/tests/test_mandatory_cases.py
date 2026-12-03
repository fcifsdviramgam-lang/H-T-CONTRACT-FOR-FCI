from datetime import date, datetime
from decimal import Decimal


def _create_op(client, headers, env, kind="RECEIPT", subtype="RAILWAY_RECEIPT", expected_bags=1000, rake="RAKE-01"):
    resp = client.post(
        "/api/v1/operations",
        headers=headers,
        json={
            "operation_kind": kind,
            "operation_subtype": subtype,
            "operation_date": date.today().isoformat(),
            "depot_id": env["depot"]["id"],
            "railway_siding_id": env["siding"]["id"],
            "contractor_id": env["contractor"]["id"],
            "contract_id": env["contract"]["id"],
            "commodity_id": env["commodity"]["id"],
            "rake_number": rake,
            "planned_wagons": 1,
            "expected_bags": expected_bags,
            "expected_weight_mt": str(Decimal(expected_bags) * Decimal("0.05")),
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_case_1_direct_wagon_to_truck_receipt(client, seeded_env):
    """
    Test Case 1: Direct wagon-to-truck receipt
    Wagon W001 = 1,000 bags; Trucks T001 (400), T002 (350), T003 (250).
    Expected: Wagon unloaded 1000, Truck loaded 1000, Wagon balance 0, Physical receipt 1000.
    """
    fh = seeded_env["field_headers"]
    op = _create_op(client, fh, seeded_env, "RECEIPT", "RAILWAY_RECEIPT", 1000)

    w = client.post(
        "/api/v1/operations/wagons",
        headers=fh,
        json={
            "operation_id": op["id"],
            "wagon_number": "W001",
            "commodity_id": seeded_env["commodity"]["id"],
            "expected_bags": 1000,
            "expected_weight_mt": "50.0000",
        },
    ).json()

    gang = client.post(
        "/api/v1/labour/gangs",
        headers=fh,
        json={"gang_code": "G001", "gang_name": "Gang One", "contractor_id": seeded_env["contractor"]["id"], "total_labour_count": 12},
    ).json()

    for reg, bags in [("T001", 400), ("T002", 350), ("T003", 250)]:
        tr = client.post(
            "/api/v1/trucks",
            headers=fh,
            json={"registration_number": reg, "contractor_id": seeded_env["contractor"]["id"]},
        ).json()
        trip = client.post(
            "/api/v1/trucks/trips",
            headers=fh,
            json={
                "trip_date": date.today().isoformat(),
                "truck_id": tr["id"],
                "operation_id": op["id"],
                "wagon_id": w["id"],
                "commodity_id": seeded_env["commodity"]["id"],
                "source_location": "Wagon W001",
                "destination_location": "Depot G-01",
                "bags_loaded": bags,
                "bags_unloaded": bags,
                "status": "TRIP_COMPLETED",
            },
        ).json()
        txn = client.post(
            "/api/v1/operations/transactions",
            headers=fh,
            json={
                "operation_id": op["id"],
                "transaction_date": date.today().isoformat(),
                "source_location": "Wagon W001",
                "destination_location": f"Truck {reg}",
                "wagon_id": w["id"],
                "truck_id": tr["id"],
                "truck_trip_id": trip["id"],
                "gang_id": gang["id"],
                "labour_count": 12,
                "activity_type_id": seeded_env["activities"]["DIRECT_WAGON_TO_TRUCK"],
                "planned_bags": bags,
                "actual_bags": bags,
                "record_physical_movement": True,
            },
        )
        assert txn.status_code == 201, txn.text

    recon = client.get(f"/api/v1/operations/wagons/{w['id']}/reconcile", headers=fh).json()
    assert recon["actual_physical_bags"] == 1000
    assert recon["total_truck_loaded_bags"] == 1000
    assert recon["balance_bags"] == 0
    assert recon["wagon_vs_truck_discrepancy"] == 0
    assert recon["total_handling_activity_volume_bags"] == 1000

    op_detail = client.get(f"/api/v1/operations/{op['id']}", headers=fh).json()
    assert op_detail["reconciliation"]["physical_bags"] == 1000


def test_case_2_multiple_gangs_one_wagon(client, seeded_env):
    """
    Test Case 2: Multiple gangs assigned to one wagon
    Wagon W002 = 1,000 bags; Gang G001 handles 600, Gang G002 handles 400.
    Expected: Total handled 1000, balance 0, gang productivity 600 and 400.
    """
    fh = seeded_env["field_headers"]
    op = _create_op(client, fh, seeded_env, "RECEIPT", "RAILWAY_RECEIPT", 1000)
    w = client.post(
        "/api/v1/operations/wagons",
        headers=fh,
        json={"operation_id": op["id"], "wagon_number": "W002", "commodity_id": seeded_env["commodity"]["id"], "expected_bags": 1000},
    ).json()

    g1 = client.post("/api/v1/labour/gangs", headers=fh, json={"gang_code": "G001", "gang_name": "Gang 1", "contractor_id": seeded_env["contractor"]["id"], "total_labour_count": 10}).json()
    g2 = client.post("/api/v1/labour/gangs", headers=fh, json={"gang_code": "G002", "gang_name": "Gang 2", "contractor_id": seeded_env["contractor"]["id"], "total_labour_count": 8}).json()

    for g, bags in [(g1, 600), (g2, 400)]:
        client.post(
            "/api/v1/operations/transactions",
            headers=fh,
            json={
                "operation_id": op["id"],
                "transaction_date": date.today().isoformat(),
                "source_location": "Wagon W002",
                "destination_location": "Platform",
                "wagon_id": w["id"],
                "gang_id": g["id"],
                "labour_count": 10 if g == g1 else 8,
                "activity_type_id": seeded_env["activities"]["WAGON_UNLOADING"],
                "planned_bags": bags,
                "actual_bags": bags,
                "start_time": "2026-12-03T08:00:00",
                "end_time": "2026-12-03T10:00:00",
                "record_physical_movement": True,
            },
        )

    recon = client.get(f"/api/v1/operations/wagons/{w['id']}/reconcile", headers=fh).json()
    assert recon["actual_physical_bags"] == 1000
    assert recon["balance_bags"] == 0

    prod = {p["gang_code"]: p for p in client.get("/api/v1/labour/productivity", headers=fh).json()}
    assert prod["G001"]["total_bags_handled"] == 600
    assert prod["G002"]["total_bags_handled"] == 400


def test_case_3_multiple_handling_activities_physical_vs_handling(client, seeded_env):
    """
    Test Case 3: Consignment of 500 bags undergoes Pilling (500), De-pilling (500),
    Truck loading (500), Stacking (500).
    Expected: Physical quantity = 500 bags (NOT 2,000), Total recorded activity volume = 2,000 bag-handlings.
    """
    fh = seeded_env["field_headers"]
    op = _create_op(client, fh, seeded_env, "RECEIPT", "RAILWAY_RECEIPT", 500)

    stages = [
        ("PILLING", True),             # Only the physical receipt boundary records physical stock!
        ("DE_PILLING", False),
        ("PLATFORM_TO_TRUCK", False),
        ("STACKING_GODOWN", False),
    ]
    for act_code, is_phys in stages:
        r = client.post(
            "/api/v1/operations/transactions",
            headers=fh,
            json={
                "operation_id": op["id"],
                "transaction_date": date.today().isoformat(),
                "source_location": "Platform",
                "destination_location": "Godown G-01",
                "activity_type_id": seeded_env["activities"][act_code],
                "planned_bags": 500,
                "actual_bags": 500,
                "record_physical_movement": is_phys,
            },
        )
        assert r.status_code == 201, r.text

    detail = client.get(f"/api/v1/operations/{op['id']}", headers=fh).json()
    recon = detail["reconciliation"]
    assert recon["physical_bags"] == 500
    assert recon["total_handling_activity_volume_bags"] == 2000


def test_case_4_railway_issue_multiple_trucks_one_wagon(client, seeded_env):
    """
    Test Case 4: Railway issue
    Trucks T001 (400), T002 (350), T003 (250) supply bags loaded into Wagon W003.
    Expected: Wagon loaded 1000, Physical issue 1000, individual truck trips & gang allocations maintained.
    """
    fh = seeded_env["field_headers"]
    op = _create_op(client, fh, seeded_env, "ISSUE", "RAILWAY_DISPATCH", 1000, rake="RAKE-ISS-01")
    w = client.post(
        "/api/v1/operations/wagons",
        headers=fh,
        json={"operation_id": op["id"], "wagon_number": "W003", "commodity_id": seeded_env["commodity"]["id"], "expected_bags": 1000},
    ).json()
    gang = client.post("/api/v1/labour/gangs", headers=fh, json={"gang_code": "G003", "gang_name": "Issue Gang", "contractor_id": seeded_env["contractor"]["id"], "total_labour_count": 14}).json()

    truck_ids = []
    for reg, bags in [("T001", 400), ("T002", 350), ("T003", 250)]:
        tr = client.post("/api/v1/trucks", headers=fh, json={"registration_number": reg, "contractor_id": seeded_env["contractor"]["id"]}).json()
        truck_ids.append(tr["id"])
        trip = client.post(
            "/api/v1/trucks/trips",
            headers=fh,
            json={
                "trip_date": date.today().isoformat(),
                "truck_id": tr["id"],
                "operation_id": op["id"],
                "wagon_id": w["id"],
                "commodity_id": seeded_env["commodity"]["id"],
                "source_location": "Godown G-01",
                "destination_location": "Wagon W003",
                "bags_loaded": bags,
                "bags_unloaded": bags,
                "status": "TRIP_COMPLETED",
            },
        ).json()
        client.post(
            "/api/v1/operations/transactions",
            headers=fh,
            json={
                "operation_id": op["id"],
                "transaction_date": date.today().isoformat(),
                "source_location": f"Truck {reg}",
                "destination_location": "Wagon W003",
                "wagon_id": w["id"],
                "truck_id": tr["id"],
                "truck_trip_id": trip["id"],
                "gang_id": gang["id"],
                "labour_count": 14,
                "activity_type_id": seeded_env["activities"]["DIRECT_TRUCK_TO_WAGON"],
                "planned_bags": bags,
                "actual_bags": bags,
                "record_physical_movement": True,
            },
        )

    alloc = client.post(
        "/api/v1/operations/allocations",
        headers=fh,
        json={
            "operation_id": op["id"],
            "gang_id": gang["id"],
            "wagon_ids": [w["id"]],
            "truck_ids": truck_ids,
            "activity_type_id": seeded_env["activities"]["DIRECT_TRUCK_TO_WAGON"],
            "planned_bags": 1000,
            "actual_bags": 1000,
        },
    )
    assert alloc.status_code == 201
    assert alloc.json()["count"] == 3  # 1 wagon x 3 trucks maintained individually
    allocations = client.get(f"/api/v1/operations/{op['id']}/live-monitor", headers=fh).json()
    assert sum(row["actual_bags"] for row in allocations) == 1000
    assert sorted(row["actual_bags"] for row in allocations) == [250, 350, 400]

    recon = client.get(f"/api/v1/operations/wagons/{w['id']}/reconcile", headers=fh).json()
    assert recon["actual_physical_bags"] == 1000
    assert recon["total_truck_trips"] == 3
    live = client.get(f"/api/v1/operations/{op['id']}/live-monitor", headers=fh).json()
    assert len(live) == 3


def test_case_5_and_6_duplicate_workslip_and_bill_calculation(client, seeded_env):
    """
    Test Case 5: Duplicate workslip prevention.
    Test Case 6: Bill calculation — illustrative test rate INR 250 per 100 bags x 2,000 bags = INR 5,000.00.
    """
    ah = seeded_env["admin_headers"]
    fh = seeded_env["field_headers"]
    op = _create_op(client, fh, seeded_env, "RECEIPT", "RAILWAY_RECEIPT", 2000)

    txn = client.post(
        "/api/v1/operations/transactions",
        headers=fh,
        json={
            "operation_id": op["id"],
            "transaction_date": date.today().isoformat(),
            "source_location": "Wagon",
            "destination_location": "Truck",
            "activity_type_id": seeded_env["activities"]["DIRECT_WAGON_TO_TRUCK"],
            "planned_bags": 2000,
            "actual_bags": 2000,
            "record_physical_movement": True,
        },
    ).json()

    # Admin verifies & approves operation/transaction
    v = client.post(f"/api/v1/operations/transactions/{txn['id']}/verify", headers=ah, json={"action": "APPROVED"})
    assert v.status_code == 200

    # Generate Workslip 1
    ws1 = client.post(
        "/api/v1/workslips/generate",
        headers=ah,
        json={
            "workslip_date": date.today().isoformat(),
            "contractor_id": seeded_env["contractor"]["id"],
            "contract_id": seeded_env["contract"]["id"],
            "depot_id": seeded_env["depot"]["id"],
            "operation_id": op["id"],
            "operation_kind": "RECEIPT",
            "transaction_ids": [txn["id"]],
        },
    )
    assert ws1.status_code == 201, ws1.text
    ws1_data = ws1.json()
    assert Decimal(ws1_data["total_amount"]) == Decimal("5000.00")

    # Approve Workslip 1
    app_ws = client.post(f"/api/v1/workslips/{ws1_data['id']}/status", headers=ah, json={"status": "APPROVED"})
    assert app_ws.status_code == 200

    # Test Case 5: Attempt to include the SAME transaction in a second workslip -> MUST fail with 409
    ws2 = client.post(
        "/api/v1/workslips/generate",
        headers=ah,
        json={
            "workslip_date": date.today().isoformat(),
            "contractor_id": seeded_env["contractor"]["id"],
            "contract_id": seeded_env["contract"]["id"],
            "depot_id": seeded_env["depot"]["id"],
            "operation_id": op["id"],
            "operation_kind": "RECEIPT",
            "transaction_ids": [txn["id"]],
        },
    )
    assert ws2.status_code == 409

    # Test Case 6: Generate Contractor Bill from approved workslip -> INR 5,000.00
    bill = client.post(
        "/api/v1/bills/generate",
        headers=ah,
        json={
            "bill_date": date.today().isoformat(),
            "contractor_id": seeded_env["contractor"]["id"],
            "contract_id": seeded_env["contract"]["id"],
            "depot_id": seeded_env["depot"]["id"],
            "billing_period_from": date.today().isoformat(),
            "billing_period_to": date.today().isoformat(),
            "workslip_ids": [ws1_data["id"]],
        },
    )
    assert bill.status_code == 201, bill.text
    bill_data = bill.json()
    assert Decimal(bill_data["gross_amount"]) == Decimal("5000.00")
    assert Decimal(bill_data["net_payable_amount"]) == Decimal("5000.00")

    # Also verify duplicate bill prevention for same workslip
    bill_dup = client.post(
        "/api/v1/bills/generate",
        headers=ah,
        json={
            "bill_date": date.today().isoformat(),
            "contractor_id": seeded_env["contractor"]["id"],
            "contract_id": seeded_env["contract"]["id"],
            "depot_id": seeded_env["depot"]["id"],
            "billing_period_from": date.today().isoformat(),
            "billing_period_to": date.today().isoformat(),
            "workslip_ids": [ws1_data["id"]],
        },
    )
    assert bill_dup.status_code in (400, 409)


def test_case_7_correction_of_approved_entry(client, seeded_env):
    """
    Test Case 7: Attempt to modify an approved handling transaction using a field user account.
    Expected: Blocked (403); Admin authorized correction succeeds, preserves original record & revision history.
    """
    ah = seeded_env["admin_headers"]
    fh = seeded_env["field_headers"]
    op = _create_op(client, fh, seeded_env, "RECEIPT", "RAILWAY_RECEIPT", 500)

    txn = client.post(
        "/api/v1/operations/transactions",
        headers=fh,
        json={
            "operation_id": op["id"],
            "transaction_date": date.today().isoformat(),
            "source_location": "Wagon",
            "destination_location": "Platform",
            "activity_type_id": seeded_env["activities"]["WAGON_UNLOADING"],
            "planned_bags": 500,
            "actual_bags": 500,
        },
    ).json()

    client.post(f"/api/v1/operations/transactions/{txn['id']}/verify", headers=ah, json={"action": "APPROVED"})

    # Field user direct edit MUST be blocked
    blocked = client.patch(f"/api/v1/operations/transactions/{txn['id']}", headers=fh, json={"actual_bags": 480})
    assert blocked.status_code == 403

    # Field user cannot invoke authorized correction either
    blocked_auth = client.post(
        f"/api/v1/operations/transactions/{txn['id']}/authorize-correction",
        headers=fh,
        json={"actual_bags": 480, "reason": "Trying to bypass"},
    )
    assert blocked_auth.status_code == 403

    # Admin authorized correction preserves original snapshot and creates revision history
    corr = client.post(
        f"/api/v1/operations/transactions/{txn['id']}/authorize-correction",
        headers=ah,
        json={"actual_bags": 480, "expected_version": 2, "reason": "Recount confirmed 20 torn bags excluded from sound tally"},
    )
    assert corr.status_code == 200, corr.text
    assert corr.json()["previous_snapshot"]["actual_bags"] == 500
    assert corr.json()["updated_snapshot"]["actual_bags"] == 480

    revs = client.get(f"/api/v1/operations/transactions/{txn['id']}/revisions", headers=ah).json()
    assert len(revs) == 1
    assert revs[0]["previous_snapshot"]["actual_bags"] == 500
    assert revs[0]["updated_snapshot"]["actual_bags"] == 480


def test_case_8_concurrent_field_users_optimistic_locking(client, seeded_env):
    """
    Test Case 8: Two users attempt to update the same wagon simultaneously.
    Expected: First succeeds (version 1 -> 2), second with stale version 1 gets 409 Conflict (no lost update).
    """
    fh = seeded_env["field_headers"]
    op = _create_op(client, fh, seeded_env, "RECEIPT", "RAILWAY_RECEIPT", 1000)
    w = client.post(
        "/api/v1/operations/wagons",
        headers=fh,
        json={"operation_id": op["id"], "wagon_number": "W008", "commodity_id": seeded_env["commodity"]["id"], "expected_bags": 1000},
    ).json()
    assert w["version"] == 1

    # User A updates with version=1 -> succeeds, increments to version=2
    u1 = client.patch(f"/api/v1/operations/wagons/{w['id']}", headers=fh, json={"expected_version": 1, "actual_bags": 600})
    assert u1.status_code == 200
    assert u1.json()["version"] == 2

    # User B submits concurrent update with stale version=1 -> MUST be rejected with 409 Conflict
    u2 = client.patch(f"/api/v1/operations/wagons/{w['id']}", headers=fh, json={"expected_version": 1, "actual_bags": 700})
    assert u2.status_code == 409

    # User B refreshes (reads version=2) and submits reconciled total -> succeeds
    u3 = client.patch(f"/api/v1/operations/wagons/{w['id']}", headers=fh, json={"expected_version": 2, "actual_bags": 1000})
    assert u3.status_code == 200
    assert u3.json()["actual_physical_bags"] == 1000
    assert u3.json()["balance_bags"] == 0
