from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO

from openpyxl import load_workbook

from app.models import RailwayRake


def operation(client, env, actor, name, day=None):
    res = client.post("/api/v1/operations", headers=actor, json={
        "operation_kind": "RECEIPT", "operation_subtype": "RAILWAY_RECEIPT",
        "operation_date": (day or date.today()).isoformat(), "depot_id": env["depot"]["id"],
        "contractor_id": env["contractor"]["id"], "contract_id": env["contract"]["id"],
        "commodity_id": env["commodity"]["id"], "railway_siding_id": env["siding"]["id"],
        "rake_number": name, "expected_bags": 999,
    })
    assert res.status_code == 201, res.text
    return res.json()


def wagon(client, env, op_id, rake_id, name):
    res = client.post("/api/v1/operations/wagons", headers=env["field_headers"], json={
        "operation_id": op_id, "rake_id": rake_id, "wagon_number": name,
        "commodity_id": env["commodity"]["id"], "expected_bags": 999,
    })
    assert res.status_code == 201, res.text
    return res.json()["id"]


def handling(client, env, op_id, bags, *, wagon_id=None, godown_id=None, day=None, physical=False):
    res = client.post("/api/v1/operations/transactions", headers=env["field_headers"], json={
        "operation_id": op_id, "transaction_date": (day or date.today()).isoformat(),
        "source_location": "Test siding", "destination_location": "Test destination",
        "activity_type_id": env["activities"]["PILLING"], "actual_bags": bags, "planned_bags": bags,
        "wagon_id": wagon_id, "godown_id": godown_id, "record_physical_movement": physical,
    })
    assert res.status_code == 201, res.text
    return res.json()


def test_dashboard_records_share_filtered_card_scope(client, db_session, seeded_env):
    env = seeded_env
    ah, fh = env["admin_headers"], env["field_headers"]
    old = date.today() - timedelta(days=1)
    op1 = operation(client, env, ah, "TEST-ALPHA")
    op2 = operation(client, env, ah, "TEST-PAPER")
    extra_rake = RailwayRake(operation_id=op1["id"], rake_number="TEST-BETA", status="ACTIVE")
    db_session.add(extra_rake)
    db_session.commit()
    wa = wagon(client, env, op1["id"], op1["rakes"][0]["id"], "QA-W-A")
    wb = wagon(client, env, op1["id"], extra_rake.id, "QA-W-B")
    wc = wagon(client, env, op2["id"], op2["rakes"][0]["id"], "QA-W-C")
    handling(client, env, op1["id"], 55, wagon_id=wa, day=old, physical=True)
    handling(client, env, op1["id"], 100, wagon_id=wa, physical=True)
    handling(client, env, op1["id"], 200, wagon_id=wb, physical=True)
    handling(client, env, op1["id"], 300, physical=True)
    handling(client, env, op2["id"], 400, wagon_id=wc, physical=True)
    filters = {"railway_siding_id": env["siding"]["id"], "rake_number": "alpha",
               "user_id": client.get("/api/v1/auth/me", headers=ah).json()["id"], "target_date": date.today().isoformat()}

    def dashboard(path="/summary", **kwargs):
        r = client.get("/api/v1/dashboard" + path, headers=ah, params={**filters, **kwargs})
        assert r.status_code == 200, r.text
        return r.json()

    summary = dashboard()["kpis"]
    for metric in ("active_railway_rakes", "total_wagons", "pending_wagons", "completed_wagons",
                   "pending_operational_approvals", "completed_truck_trips", "available_labour_gangs"):
        assert summary[metric] == len(dashboard("/drilldown/" + metric)), metric
    assert summary["today_receipt_bags"] == 100
    assert sum(row["physical_bags"] for row in dashboard("/drilldown/today_receipt_bags")) == 100
    assert Decimal(summary["total_quantity_handled_mt"]) == Decimal("5.0000")
    assert [row["wagon_number"] for row in dashboard("/drilldown/total_wagons")] == ["QA-W-A"]
    assert dashboard("/drilldown/total_wagons", offset=1, limit=1) == []
    assert dashboard(target_date=old.isoformat())["kpis"]["today_receipt_bags"] == 55
    assert dashboard(railway_siding_id=99999)["kpis"]["total_wagons"] == 0
    assert dashboard(user_id=99999)["kpis"]["total_wagons"] == 0
    assert dashboard(rake_number="%")["kpis"]["total_wagons"] == 0
    assert client.get("/api/v1/dashboard/drilldown/total_bill_amount", headers=fh).status_code == 403


def test_verified_mis_reports_group_only_linked_approved_handling(client, seeded_env):
    env = seeded_env
    ah, fh = env["admin_headers"], env["field_headers"]
    op = operation(client, env, ah, "MIS-QA-RAKE")
    other = operation(client, env, ah, "MIS-PENDING")
    w = wagon(client, env, op["id"], op["rakes"][0]["id"], "MIS-WAGON")
    handling(client, env, op["id"], 110, wagon_id=w, godown_id=env["godown"]["id"])
    handling(client, env, op["id"], 17)
    handling(client, env, other["id"], 400)
    ok = client.post(f"/api/v1/operations/{op['id']}/workflow", headers=ah, json={"action": "APPROVED"})
    assert ok.status_code == 200, ok.text
    for name in ("rake_handling", "commodity_handling", "godown_activity"):
        base = "/api/v1/reports/" + name
        denied = client.get(base, headers=fh)
        assert denied.status_code == 403
        data = client.get(base, headers=ah)
        assert data.status_code == 200, data.text
        assert int(data.json()["totals"][-2]) == 127
        if name == "godown_activity":
            assert "Activity" in data.json()["headers"]
            assert {row[4] for row in data.json()["rows"]} == {"Pilling"}
        assert client.get(base, headers=ah, params={"date_to": str(date.today() - timedelta(days=1))}).json()["rows"] == []
        assert client.get(base + "/export/pdf", headers=ah).content.startswith(b"%PDF")
    rake = "/api/v1/reports/rake_handling"
    rows = client.get(rake, headers=ah).json()["rows"]
    assert {row[3]: row[5] for row in rows} == {"MIS-QA-RAKE": 110, "No linked rake": 17}
    narrowed = client.get(rake, headers=ah, params={"search": "mis-qa-rake"}).json()
    assert narrowed["total_count"] == 1 and narrowed["totals"][5] == "110"
    resp = client.get(rake + "/export/excel", headers=ah, params={"search": "MIS-QA-RAKE"})
    book = load_workbook(BytesIO(resp.content), data_only=True)
    assert any("MIS-QA-RAKE" in row for row in book.active.values)
    assert not any("No linked rake" in row for row in book.active.values)
    book.close()
