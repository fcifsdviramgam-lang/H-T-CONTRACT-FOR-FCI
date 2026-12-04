from datetime import date


def test_rbac_field_user_restrictions(client, seeded_env):
    """Field users cannot modify rates, manage users, generate workslips/bills, or view audit logs."""
    fh = seeded_env["field_headers"]
    assert client.get("/api/v1/users", headers=fh).status_code == 403
    assert client.get("/api/v1/audit", headers=fh).status_code == 403
    assert client.get("/api/v1/workslips", headers=fh).status_code == 403
    assert client.get("/api/v1/bills", headers=fh).status_code == 403
    assert client.post("/api/v1/ai/query", headers=fh, json={"question": "pending wagons"}).status_code == 403
    assert client.post(
        "/api/v1/contracts/rates",
        headers=fh,
        json={
            "contract_id": seeded_env["contract"]["id"],
            "activity_type_id": seeded_env["activities"]["PILLING"],
            "schedule_item_number": "X1",
            "description": "Unauthorized",
            "unit_of_measurement": "PER_BAG",
            "base_rate": "10",
            "effective_from": "2026-01-01",
        },
    ).status_code == 403


def test_login_rate_limiting(client, seeded_env):
    """Brute-force login attempts are rate-limited with HTTP 429."""
    for _ in range(5):
        r = client.post("/api/v1/auth/login", json={"username": "field1", "password": "WrongPassword!"})
        assert r.status_code == 401
    r6 = client.post("/api/v1/auth/login", json={"username": "field1", "password": "WrongPassword!"})
    assert r6.status_code == 429


def test_idempotency_prevents_double_click_duplicates(client, seeded_env):
    fh = seeded_env["field_headers"]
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
            "expected_bags": 200,
        },
    ).json()

    payload = {
        "operation_id": op["id"],
        "transaction_date": date.today().isoformat(),
        "source_location": "Truck",
        "destination_location": "Godown",
        "activity_type_id": seeded_env["activities"]["STACKING_GODOWN"],
        "planned_bags": 200,
        "actual_bags": 200,
        "idempotency_key": "offline-sync-key-001",
    }
    r1 = client.post("/api/v1/operations/transactions", headers=fh, json=payload)
    r2 = client.post("/api/v1/operations/transactions", headers=fh, json=payload)
    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["id"] == r2.json()["id"]
    assert r2.json().get("deduplicated") is True


def test_dashboard_reports_pdf_excel_and_ai(client, seeded_env):
    ah = seeded_env["admin_headers"]
    fh = seeded_env["field_headers"]

    # Create a quick receipt + transaction + workslip + bill to verify PDF/Excel exports & AI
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
            "expected_bags": 400,
        },
    ).json()
    txn = client.post(
        "/api/v1/operations/transactions",
        headers=fh,
        json={
            "operation_id": op["id"],
            "transaction_date": date.today().isoformat(),
            "source_location": "Wagon",
            "destination_location": "Truck",
            "activity_type_id": seeded_env["activities"]["DIRECT_WAGON_TO_TRUCK"],
            "planned_bags": 400,
            "actual_bags": 400,
            "record_physical_movement": True,
        },
    ).json()
    client.post(f"/api/v1/operations/transactions/{txn['id']}/verify", headers=ah, json={"action": "APPROVED"})

    ws = client.post(
        "/api/v1/workslips/generate",
        headers=ah,
        json={
            "workslip_date": date.today().isoformat(),
            "contractor_id": seeded_env["contractor"]["id"],
            "contract_id": seeded_env["contract"]["id"],
            "depot_id": seeded_env["depot"]["id"],
            "operation_id": op["id"],
            "operation_kind": "RECEIPT",
        },
    ).json()
    client.post(f"/api/v1/workslips/{ws['id']}/status", headers=ah, json={"status": "APPROVED"})

    # Workslip PDF & Excel
    pdf_r = client.get(f"/api/v1/workslips/{ws['id']}/export/pdf", headers=ah)
    assert pdf_r.status_code == 200 and pdf_r.content.startswith(b"%PDF")
    xlsx_r = client.get(f"/api/v1/workslips/{ws['id']}/export/excel", headers=ah)
    assert xlsx_r.status_code == 200 and len(xlsx_r.content) > 500

    # Dashboard summary & drilldown
    dash = client.get("/api/v1/dashboard/summary", headers=ah)
    assert dash.status_code == 200
    assert dash.json()["kpis"]["today_receipt_bags"] == 400

    # MIS Report PDF & Excel
    rep_pdf = client.get("/api/v1/reports/daily_receipt/export/pdf", headers=ah)
    assert rep_pdf.status_code == 200 and rep_pdf.content.startswith(b"%PDF")
    rep_xlsx = client.get("/api/v1/reports/daily_receipt/export/excel", headers=ah)
    assert rep_xlsx.status_code == 200 and len(rep_xlsx.content) > 500

    # AI Operational Assistant (read-only)
    ai_resp = client.post("/api/v1/ai/query", headers=ah, json={"question": "How many bags were handled today?"})
    assert ai_resp.status_code == 200
    assert ai_resp.json()["read_only_verified"] is True
    assert ai_resp.json()["data"]["total_handling_bags"] == 400

    # Audit log recorded actions
    audit = client.get("/api/v1/audit", headers=ah).json()
    assert len(audit) >= 5

    # Health check
    health = client.get("/health")
    assert health.status_code == 200 and health.json()["status"] == "ok"
