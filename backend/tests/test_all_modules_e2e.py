import io
from datetime import date, timedelta
from decimal import Decimal
from openpyxl import Workbook


def test_module_auth_password_change_and_user_lifecycle(client, seeded_env):
    ah = seeded_env["admin_headers"]
    fh = seeded_env["field_headers"]

    # Admin lists users and suspends/reactivates field1
    users = client.get("/api/v1/users", headers=ah).json()
    field_u = next(u for u in users if u["username"] == "field1")
    assert field_u["must_change_password"] is False  # Fixture completed the first-login password workflow.

    # Suspend field1 -> token must be rejected with 403
    r_susp = client.patch(f"/api/v1/users/{field_u['id']}", headers=ah, json={"status": "SUSPENDED"})
    assert r_susp.status_code == 200
    assert client.get("/api/v1/auth/me", headers=fh).status_code == 403

    # Reactivate field1
    client.patch(f"/api/v1/users/{field_u['id']}", headers=ah, json={"status": "ACTIVE"})
    from tests.conftest import auth_headers, login_token
    fh = auth_headers(login_token(client, 'field1', 'FieldPass@123'))
    assert client.get("/api/v1/auth/me", headers=fh).status_code == 200

    # Field user changes temporary password
    r_cp = client.post(
        "/api/v1/auth/change-password",
        headers=fh,
        json={"current_password": "FieldPass@123", "new_password": "NewFieldPass@456"},
    )
    assert r_cp.status_code == 200
    # Password changes revoke old bearer tokens; continue with the replacement session.
    fh = {"Authorization": f"Bearer {r_cp.json()['access_token']}"}
    me = client.get("/api/v1/auth/me", headers=fh).json()
    assert me["must_change_password"] is False

    # Admin resets password back
    r_rst = client.post(
        f"/api/v1/users/{field_u['id']}/reset-password",
        headers=ah,
        json={"new_temporary_password": "ResetPass@789", "must_change_password": True},
    )
    assert r_rst.status_code == 200
    r_login = client.post("/api/v1/auth/login", json={"username": "field1", "password": "ResetPass@789"})
    assert r_login.status_code == 200 and r_login.json()["user"]["must_change_password"] is True


def test_module_location_isolation_and_masters_settings(client, seeded_env):
    ah = seeded_env["admin_headers"]
    fh = seeded_env["field_headers"]

    # Create a second depot DEP02 that field1 is NOT assigned to
    dep2 = client.post("/api/v1/masters/depots", headers=ah, json={"code": "DEP02", "name": "Other Depot"}).json()

    # Field1 should only see DEP01 in depot list
    depots_f = client.get("/api/v1/masters/depots", headers=fh).json()
    assert all(d["id"] != dep2["id"] for d in depots_f)

    # Field1 creating operation in DEP02 must be blocked (403)
    r_denied = client.post(
        "/api/v1/operations",
        headers=fh,
        json={
            "operation_kind": "RECEIPT",
            "operation_subtype": "ROAD_RECEIPT",
            "operation_date": date.today().isoformat(),
            "depot_id": dep2["id"],
            "contractor_id": seeded_env["contractor"]["id"],
            "contract_id": seeded_env["contract"]["id"],
            "commodity_id": seeded_env["commodity"]["id"],
            "expected_bags": 100,
        },
    )
    assert r_denied.status_code == 403

    # App settings CRUD (Admin)
    r_set = client.put("/api/v1/masters/settings/workslip_header_title", headers=ah, json={"value": "FCI CUSTOM WORKSLIP"})
    assert r_set.status_code == 200
    settings_list = client.get("/api/v1/masters/settings", headers=ah).json()
    assert any(s["key"] == "workslip_header_title" and s["value"] == "FCI CUSTOM WORKSLIP" for s in settings_list)


def test_module_contracts_sor_percent_and_historical_rate_revision(client, seeded_env):
    ah = seeded_env["admin_headers"]
    cid = seeded_env["contract"]["id"]
    wafery_id = seeded_env["activities"]["WAFERY"]

    # Create SOR +10% rate: base 200 -> effective 220.0000
    r_create = client.post(
        "/api/v1/contracts/rates",
        headers=ah,
        json={
            "contract_id": cid,
            "activity_type_id": wafery_id,
            "schedule_item_number": "SCH-WAF",
            "description": "Wafery SOR +10%",
            "unit_of_measurement": "PER_MT",
            "rate_mode": "SOR_PERCENT",
            "base_rate": "200.0000",
            "sor_percent_adjustment": "10.0000",
            "effective_from": "2026-01-01",
            "is_billable": True,
        },
    )
    assert r_create.status_code == 201
    assert Decimal(r_create.json()["effective_rate"]) == Decimal("220.0000")

    # Revise rate effective tomorrow to base 250 (+10% = 275.0000)
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    r_rev = client.post(
        f"/api/v1/contracts/rates/{r_create.json()['id']}/revise",
        headers=ah,
        json={"new_base_rate": "250.0000", "sor_percent_adjustment": "10.0000", "effective_from": tomorrow, "reason": "Annual SOR revision"},
    )
    assert r_rev.status_code == 200
    assert Decimal(r_rev.json()["new_effective_rate"]) == Decimal("275.0000")


def test_module_excel_wagon_import_and_gang_conflict_and_subgroup(client, seeded_env):
    fh = seeded_env["field_headers"]
    op1 = client.post(
        "/api/v1/operations",
        headers=seeded_env["admin_headers"],
        json={
            "operation_kind": "RECEIPT",
            "operation_subtype": "RAILWAY_RECEIPT",
            "operation_date": date.today().isoformat(),
            "depot_id": seeded_env["depot"]["id"],
            "contractor_id": seeded_env["contractor"]["id"],
            "contract_id": seeded_env["contract"]["id"],
            "commodity_id": seeded_env["commodity"]["id"],
            "expected_bags": 2000,
        },
    ).json()
    op2 = client.post(
        "/api/v1/operations",
        headers=seeded_env["admin_headers"],
        json={
            "operation_kind": "ISSUE",
            "operation_subtype": "RAILWAY_DISPATCH",
            "operation_date": date.today().isoformat(),
            "depot_id": seeded_env["depot"]["id"],
            "contractor_id": seeded_env["contractor"]["id"],
            "contract_id": seeded_env["contract"]["id"],
            "commodity_id": seeded_env["commodity"]["id"],
            "expected_bags": 1000,
        },
    ).json()

    # Build in-memory Excel file with 2 wagons + 1 duplicate
    wb = Workbook()
    ws = wb.active
    ws.append(["wagon_number", "wagon_type", "expected_bags", "expected_weight_mt", "remarks"])
    ws.append(["W-IMP-01", "BCN", 1000, 50.0, "Good"])
    ws.append(["W-IMP-02", "BCNHL", 1000, 50.0, "Good"])
    ws.append(["W-IMP-01", "BCN", 1000, 50.0, "Duplicate"])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    r_imp = client.post(
        f"/api/v1/operations/{op1['id']}/wagons/import-excel",
        headers=fh,
        files={"file": ("wagons.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r_imp.status_code == 200
    assert r_imp.json()["imported"] == 2
    assert len(r_imp.json()["skipped"]) == 1

    # Gang conflict detection across two active operations
    gang = client.post("/api/v1/labour/gangs", headers=fh, json={"gang_code": "G-CONF", "gang_name": "Conflict Test Gang", "contractor_id": seeded_env["contractor"]["id"], "total_labour_count": 10}).json()
    a1 = client.post(
        "/api/v1/operations/allocations",
        headers=fh,
        json={"operation_id": op1["id"], "gang_id": gang["id"], "activity_type_id": seeded_env["activities"]["WAGON_UNLOADING"], "planned_bags": 500},
    )
    assert a1.status_code == 201

    # Simultaneous allocation to op2 WITHOUT subgroup must return 409
    a2_conflict = client.post(
        "/api/v1/operations/allocations",
        headers=fh,
        json={"operation_id": op2["id"], "gang_id": gang["id"], "activity_type_id": seeded_env["activities"]["WAGON_LOADING"], "planned_bags": 500},
    )
    assert a2_conflict.status_code == 409

    # Simultaneous allocation to op2 WITH explicit subgroup_label succeeds
    a2_split = client.post(
        "/api/v1/operations/allocations",
        headers=fh,
        json={"operation_id": op2["id"], "gang_id": gang["id"], "subgroup_label": "Subgroup-B", "activity_type_id": seeded_env["activities"]["WAGON_LOADING"], "planned_bags": 500},
    )
    assert a2_split.status_code == 201


def test_module_labour_transfer_attendance_and_truck_conflict(client, seeded_env):
    fh = seeded_env["field_headers"]
    g1 = client.post("/api/v1/labour/gangs", headers=fh, json={"gang_code": "G-A", "gang_name": "Gang A", "contractor_id": seeded_env["contractor"]["id"]}).json()
    g2 = client.post("/api/v1/labour/gangs", headers=fh, json={"gang_code": "G-B", "gang_name": "Gang B", "contractor_id": seeded_env["contractor"]["id"]}).json()
    lab = client.post("/api/v1/labour/labourers", headers=fh, json={"labour_code": "L001", "full_name": "Ramesh Kumar", "contractor_id": seeded_env["contractor"]["id"], "current_gang_id": g1["id"]}).json()

    # Transfer labourer from G-A to G-B
    tr = client.post("/api/v1/labour/gangs/transfer", headers=fh, json={"labourer_id": lab["id"], "target_gang_id": g2["id"], "is_temporary_transfer": True})
    assert tr.status_code == 200

    # Bulk attendance on G-B marks Ramesh present
    ba = client.post("/api/v1/labour/attendance/bulk", headers=fh, json={"attendance_date": date.today().isoformat(), "shift": "DAY", "gang_id": g2["id"], "status": "PRESENT"})
    assert ba.status_code == 201 and ba.json()["marked_count"] == 1

    # Truck duplicate registration blocked (409)
    t1 = client.post("/api/v1/trucks", headers=fh, json={"registration_number": "gj02 ab 9999", "contractor_id": seeded_env["contractor"]["id"]})
    assert t1.status_code == 201 and t1.json()["registration_number"] == "GJ02AB9999"
    t1_dup = client.post("/api/v1/trucks", headers=fh, json={"registration_number": "GJ02AB9999", "contractor_id": seeded_env["contractor"]["id"]})
    assert t1_dup.status_code == 409

    # Truck conflicting active trip blocked (409), multi-trip after completion succeeds
    op = client.post(
        "/api/v1/operations",
        headers=seeded_env["admin_headers"],
        json={
            "operation_kind": "RECEIPT",
            "operation_subtype": "ROAD_RECEIPT",
            "operation_date": date.today().isoformat(),
            "depot_id": seeded_env["depot"]["id"],
            "contractor_id": seeded_env["contractor"]["id"],
            "contract_id": seeded_env["contract"]["id"],
            "commodity_id": seeded_env["commodity"]["id"],
            "expected_bags": 800,
        },
    ).json()

    trip1 = client.post(
        "/api/v1/trucks/trips",
        headers=fh,
        json={
            "trip_date": date.today().isoformat(),
            "truck_id": t1.json()["id"],
            "operation_id": op["id"],
            "commodity_id": seeded_env["commodity"]["id"],
            "source_location": "Siding",
            "destination_location": "Depot",
            "bags_loaded": 400,
            "status": "IN_TRANSIT",
        },
    )
    assert trip1.status_code == 201

    trip_conflict = client.post(
        "/api/v1/trucks/trips",
        headers=fh,
        json={
            "trip_date": date.today().isoformat(),
            "truck_id": t1.json()["id"],
            "operation_id": op["id"],
            "commodity_id": seeded_env["commodity"]["id"],
            "source_location": "Siding",
            "destination_location": "Depot",
            "bags_loaded": 400,
            "status": "LOADING_IN_PROGRESS",
        },
    )
    assert trip_conflict.status_code == 409

    # Complete trip1 -> now same truck can perform trip2 on same day
    client.patch(f"/api/v1/trucks/trips/{trip1.json()['id']}", headers=fh, json={"bags_unloaded": 400, "status": "TRIP_COMPLETED"})
    trip2 = client.post(
        "/api/v1/trucks/trips",
        headers=fh,
        json={
            "trip_date": date.today().isoformat(),
            "truck_id": t1.json()["id"],
            "operation_id": op["id"],
            "commodity_id": seeded_env["commodity"]["id"],
            "source_location": "Siding",
            "destination_location": "Depot",
            "bags_loaded": 400,
            "bags_unloaded": 400,
            "status": "TRIP_COMPLETED",
        },
    )
    assert trip2.status_code == 201


def test_module_workslip_partial_inclusion_composite_guard_and_bill_payments(client, seeded_env):
    ah = seeded_env["admin_headers"]
    fh = seeded_env["field_headers"]
    op = client.post(
        "/api/v1/operations",
        headers=seeded_env["admin_headers"],
        json={
            "operation_kind": "RECEIPT",
            "operation_subtype": "RAILWAY_RECEIPT",
            "operation_date": date.today().isoformat(),
            "depot_id": seeded_env["depot"]["id"],
            "contractor_id": seeded_env["contractor"]["id"],
            "contract_id": seeded_env["contract"]["id"],
            "commodity_id": seeded_env["commodity"]["id"],
            "expected_bags": 1000,
        },
    ).json()

    # Composite activity (DIRECT_WAGON_TO_TRUCK) + excluded sub-activity (WAGON_UNLOADING)
    t_comp = client.post(
        "/api/v1/operations/transactions",
        headers=fh,
        json={
            "operation_id": op["id"],
            "transaction_date": date.today().isoformat(),
            "source_location": "Wagon",
            "destination_location": "Truck",
            "activity_type_id": seeded_env["activities"]["DIRECT_WAGON_TO_TRUCK"],
            "planned_bags": 1000,
            "actual_bags": 1000,
            "record_physical_movement": True,
        },
    ).json()
    t_sub = client.post(
        "/api/v1/operations/transactions",
        headers=fh,
        json={
            "operation_id": op["id"],
            "transaction_date": date.today().isoformat(),
            "source_location": "Wagon",
            "destination_location": "Platform",
            "activity_type_id": seeded_env["activities"]["WAGON_UNLOADING"],
            "planned_bags": 1000,
            "actual_bags": 1000,
            "record_physical_movement": False,
        },
    ).json()

    # Approve entire operation -> approves child txns
    assert client.post(f"/api/v1/operations/{op['id']}/workflow", headers=ah, json={"action": "APPROVED"}).status_code == 200

    # Partial inclusion: include 600 of 1000 bags in WS1; WAGON_UNLOADING must be auto-excluded by composite guard!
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
            "partial_quantities": {str(t_comp["id"]): 600},
        },
    )
    assert ws1.status_code == 201, ws1.text
    assert ws1.json()["total_bags"] == 600
    assert Decimal(ws1.json()["total_amount"]) == Decimal("1500.00")

    # Remaining 400 bags included in WS2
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
            "transaction_ids": [t_comp["id"]],
        },
    )
    assert ws2.status_code == 201, ws2.text
    assert ws2.json()["total_bags"] == 400

    # Approve both workslips and generate bill with GST 18%, TDS 2%, Recovery 100, Penalty 50
    client.post(f"/api/v1/workslips/{ws1.json()['id']}/status", headers=ah, json={"status": "APPROVED"})
    client.post(f"/api/v1/workslips/{ws2.json()['id']}/status", headers=ah, json={"status": "APPROVED"})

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
            "workslip_ids": [ws1.json()["id"], ws2.json()["id"]],
            "gst_percent": "18.000",
            "tds_percent": "2.000",
            "authorized_recoveries": "100.00",
            "penalties": "50.00",
        },
    )
    assert bill.status_code == 201, bill.text
    bd = bill.json()
    # Gross = 2500, GST 18% = 450, TDS 2% = 50, Rec = 100, Pen = 50 -> Net = 2500 + 450 - 50 - 100 - 50 = 2750.00
    assert Decimal(bd["gross_amount"]) == Decimal("2500.00")
    assert Decimal(bd["net_payable_amount"]) == Decimal("2750.00")

        # Payment on DRAFT bill must be rejected (400)
    p_draft = client.post(f"/api/v1/bills/{bd['id']}/payments", headers=ah, json={"payment_date": date.today().isoformat(), "amount": "100.00", "payment_reference": "UTR000"})
    assert p_draft.status_code == 400

    # Approve bill, verify overpayment rejected (400), then partial + final payment
    assert client.post(f"/api/v1/bills/{bd['id']}/status", headers=ah, json={"status": "APPROVED"}).status_code == 200
    p_over = client.post(f"/api/v1/bills/{bd['id']}/payments", headers=ah, json={"payment_date": date.today().isoformat(), "amount": "9999.00", "payment_reference": "UTROVER"})
    assert p_over.status_code == 400
    p1 = client.post(f"/api/v1/bills/{bd['id']}/payments", headers=ah, json={"payment_date": date.today().isoformat(), "amount": "1000.00", "payment_reference": "UTR001"})
    assert p1.status_code == 201 and p1.json()["status"] == "PARTIALLY_PAID"
    p2 = client.post(f"/api/v1/bills/{bd['id']}/payments", headers=ah, json={"payment_date": date.today().isoformat(), "amount": "1750.00", "payment_reference": "UTR002"})
    assert p2.status_code == 201 and p2.json()["status"] == "PAID"

    # Authorized correction reducing bags below already-workslipped quantity must be rejected (409)
    r_bad_corr = client.post(f"/api/v1/operations/transactions/{t_comp['id']}/authorize-correction", headers=ah, json={"actual_bags": 500, "reason": "Attempt under-bill"})
    assert r_bad_corr.status_code == 409

    # Bill PDF & Excel exports
    assert client.get(f"/api/v1/bills/{bd['id']}/export/pdf", headers=ah).content.startswith(b"%PDF")
    assert len(client.get(f"/api/v1/bills/{bd['id']}/export/excel", headers=ah).content) > 500


def test_module_all_mis_reports_dashboard_filters_and_ai_intents(client, seeded_env):
    ah = seeded_env["admin_headers"]
    fh = seeded_env["field_headers"]

    # All 14 MIS reports must return HTTP 200
    for rtype in [
        "daily_receipt", "daily_issue", "wagon_handling", "pending_wagons",
        "quantity_discrepancy", "truck_movement", "pending_truck_trips",
        "activity_handling", "labour_attendance", "workslip_register",
        "approved_workslips", "unbilled_workslips", "bill_register", "payment_status",
    ]:
        r = client.get(f"/api/v1/reports/{rtype}", headers=ah)
        assert r.status_code == 200, f"Report {rtype} failed: {r.text}"

    # Dashboard filter with non-matching rake returns 0 wagons (tests Bug #1 fix!)
    dash_empty = client.get("/api/v1/dashboard/summary?rake_number=NO_SUCH_RAKE", headers=ah).json()
    assert dash_empty["kpis"]["total_wagons"] == 0
    assert dash_empty["kpis"]["active_railway_rakes"] == 0

    # Field user cannot drill into financial workslips/bills
    assert client.get("/api/v1/dashboard/drilldown/pending_workslips", headers=fh).status_code == 403
    assert client.get("/api/v1/dashboard/drilldown/pending_contractor_bills", headers=fh).status_code == 403

    # All 10 AI Assistant operational intents return verified read-only responses
    for q in [
        "How many bags were handled today?",
        "Which wagons are pending?",
        "Which gang is currently available?",
        "Which gang handled the maximum bags today?",
        "How many trucks are in transit?",
        "Which wagon has a quantity discrepancy?",
        "Which approved workslips are not billed?",
        "What is the total handling expenditure this month?",
        "Are any handling transactions duplicated?",
        "Which operations are taking longer than expected?",
    ]:
        r = client.post("/api/v1/ai/query", headers=ah, json={"question": q})
        assert r.status_code == 200 and r.json()["read_only_verified"] is True, f"AI failed on '{q}': {r.text}"


def test_logic_gang_release_and_returned_operation_unlock(client, seeded_env):
    ah = seeded_env["admin_headers"]
    fh = seeded_env["field_headers"]
    op = client.post(
        "/api/v1/operations",
        headers=seeded_env["admin_headers"],
        json={
            "operation_kind": "ISSUE",
            "operation_subtype": "RAILWAY_DISPATCH",
            "operation_date": date.today().isoformat(),
            "depot_id": seeded_env["depot"]["id"],
            "contractor_id": seeded_env["contractor"]["id"],
            "contract_id": seeded_env["contract"]["id"],
            "commodity_id": seeded_env["commodity"]["id"],
            "expected_bags": 500,
        },
    ).json()
    gang = client.post("/api/v1/labour/gangs", headers=fh, json={"gang_code": "G-REL", "gang_name": "Release Gang", "contractor_id": seeded_env["contractor"]["id"], "total_labour_count": 10}).json()

    # Allocate -> ENGAGED, Complete -> automatically released to AVAILABLE
    alloc = client.post("/api/v1/operations/allocations", headers=fh, json={"operation_id": op["id"], "gang_id": gang["id"], "activity_type_id": seeded_env["activities"]["WAGON_LOADING"], "planned_bags": 500}).json()
    aid = alloc["created_assignment_ids"][0]
    done = client.patch(f"/api/v1/operations/allocations/{aid}", headers=fh, json={"status": "COMPLETED", "actual_bags": 500})
    assert done.status_code == 200 and done.json()["gang_availability_status"] == "AVAILABLE"

    # Record transaction, approve operation, then Admin returns operation -> child transaction unlocks for Field User edit
    tx = client.post(
        "/api/v1/operations/transactions",
        headers=fh,
        json={
            "operation_id": op["id"],
            "transaction_date": date.today().isoformat(),
            "source_location": "Godown",
            "destination_location": "Wagon",
            "activity_type_id": seeded_env["activities"]["WAGON_LOADING"],
            "planned_bags": 500,
            "actual_bags": 450,
        },
    ).json()
    client.post(f"/api/v1/operations/{op['id']}/workflow", headers=ah, json={"action": "APPROVED"})
    assert client.patch(f"/api/v1/operations/transactions/{tx['id']}", headers=fh, json={"actual_bags": 500}).status_code == 403

    client.post(f"/api/v1/operations/{op['id']}/workflow", headers=ah, json={"action": "RETURNED", "remarks": "Please fix bag tally"})
    fixed = client.patch(f"/api/v1/operations/transactions/{tx['id']}", headers=fh, json={"expected_version": 1, "actual_bags": 500})
    assert fixed.status_code == 200 and fixed.json()["actual_bags"] == 500
