from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO

from openpyxl import load_workbook

from tests.conftest import auth_headers, login_token


def create_operation(client, env, *, date_offset=0, bags=10, depot_id=None):
    result = client.post("/api/v1/operations", headers=env["admin_headers"], json={
        "operation_kind": "RECEIPT", "operation_subtype": "RAILWAY_RECEIPT",
        "operation_date": (date.today() + timedelta(days=date_offset)).isoformat(),
        "depot_id": depot_id or env["depot"]["id"], "contractor_id": env["contractor"]["id"],
        "contract_id": env["contract"]["id"], "commodity_id": env["commodity"]["id"], "expected_bags": bags,
    })
    assert result.status_code == 201, result.text
    return result.json()


def test_field_views_follow_depot_assignment(client, seeded_env):
    ah, fh = seeded_env["admin_headers"], seeded_env["field_headers"]
    own = create_operation(client, seeded_env)
    res = client.post("/api/v1/masters/depots", headers=ah, json={"code": "DEP02", "name": "Second Test Depot"})
    assert res.status_code == 201, res.text
    another = res.json()["id"]
    new_contract = client.post("/api/v1/contracts", headers=ah, json={
        "contract_number": "AUDIT-DEP02", "contract_type": "HTC", "depot_id": another,
        "contractor_id": seeded_env["contractor"]["id"], "commencement_date": "2026-01-01", "expiry_date": "2027-12-31",
    })
    assert new_contract.status_code == 201, new_contract.text
    other_env = {**seeded_env, "contract": new_contract.json()}
    other = create_operation(client, other_env, depot_id=another)
    for op, wagon in ((own, "AUDIT-OWN"), (other, "AUDIT-OTHER")):
        result = client.post("/api/v1/operations/wagons", headers=ah, json={
            "operation_id": op["id"], "wagon_number": wagon, "commodity_id": seeded_env["commodity"]["id"], "expected_bags": 10,
        })
        assert result.status_code == 201, result.text

    blank_user = client.post("/api/v1/users", headers=ah, json={
        "username": "unassigned", "full_name": "Unassigned fixture", "temporary_password": "Temporary@123",
        "role_code": "FIELD_USER", "locations": [],
    })
    assert blank_user.status_code == 201, blank_user.text
    empty = auth_headers(login_token(client, "unassigned", "Temporary@123"))
    changed = client.post('/api/v1/auth/change-password', headers=empty,
                          json={'current_password': 'Temporary@123', 'new_password': 'UnassignedChanged@123'})
    assert changed.status_code == 200, changed.text
    empty = auth_headers(changed.json()['access_token'])

    assert [op["id"] for op in client.get("/api/v1/operations", headers=fh).json()] == [own["id"]]
    assert client.get("/api/v1/operations", headers=empty).json() == []
    assert client.get(f"/api/v1/operations/{own['id']}", headers=empty).status_code == 403
    assert client.get(f"/api/v1/operations/{other['id']}", headers=fh).status_code == 403
    assert client.get("/api/v1/masters/depots", headers=empty).json() == []
    assert client.get("/api/v1/masters/sidings", headers=empty).json() == []
    assert client.get("/api/v1/masters/godowns", headers=empty).json() == []
    summary_url = "/api/v1/dashboard/summary"
    detail_url = "/api/v1/dashboard/drilldown/pending_wagons"
    for auth, count in ((ah, 2), (fh, 1), (empty, 0)):
        assert client.get(summary_url, headers=auth).json()["kpis"]["pending_wagons"] == count
        assert len(client.get(detail_url, headers=auth).json()) == count
    assert client.get("/api/v1/trucks/trips", headers=empty).json() == []
    recon = "/api/v1/trucks/reconciliation"
    assert len(client.get(recon, headers=fh).json()) == 1
    assert client.get(recon, headers=fh, params={"operation_id": other["id"]}).json() == []
    assert client.get(recon, headers=empty).json() == []

    # Existing siding-only assignments continue to work for the associated depot.
    res = client.patch(f"/api/v1/users/{blank_user.json()['id']}", headers=ah, json={
        "locations": [{"railway_siding_id": seeded_env["siding"]["id"]}],
    })
    assert res.status_code == 200, res.text
    assert [op["id"] for op in client.get("/api/v1/operations", headers=empty).json()] == [own["id"]]



def test_report_exports_and_totals_use_applied_filters(client, seeded_env):
    ah = seeded_env["admin_headers"]
    old = create_operation(client, seeded_env, date_offset=-3, bags=27)
    today = create_operation(client, seeded_env, bags=781)
    uri = "/api/v1/reports/daily_receipt"
    params = {"search": old["operation_number"].lower(), "date_from": old["operation_date"], "date_to": today["operation_date"]}
    result = client.get(uri, headers=ah, params=params)
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["total_count"] == 1 and data["rows"][0][0] == old["operation_number"]
    assert Decimal(data["totals"][5]) == 27
    workbook = client.get(uri + "/export/excel", headers=ah, params=params)
    assert workbook.status_code == 200, workbook.text
    book = load_workbook(BytesIO(workbook.content), data_only=True)
    rows = list(book.active.values)
    assert any(row[0] == old["operation_number"] for row in rows)
    assert not any(row[0] == today["operation_number"] for row in rows)
    total, = [row for row in rows if row[0] == "TOTAL"]
    assert Decimal(total[5]) == 27
    book.close()
    pdf = client.get(uri + "/export/pdf", headers=ah, params=params)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
    assert client.get(uri, headers=ah, params={"page_size": 0}).status_code == 422
    assert client.get(uri, headers=ah, params={"page_size": 1, "page": 2}).json()["rows"][0][0] == old["operation_number"]
    assert client.get(uri, headers=ah, params={"date_from": today["operation_date"], "date_to": old["operation_date"]}).status_code == 400

    # Wagon reports use the linked operation date.
    for op, wagon in ((old, "AUDIT-W-OLD"), (today, "AUDIT-W-NEW")):
        r = client.post("/api/v1/operations/wagons", headers=ah, json={
            "operation_id": op["id"], "wagon_number": wagon, "commodity_id": seeded_env["commodity"]["id"], "expected_bags": 30,
        })
        assert r.status_code == 201, r.text
    found = client.get("/api/v1/reports/wagon_handling", headers=ah, params={"date_from": today["operation_date"]}).json()
    assert [row[0] for row in found["rows"]] == ["AUDIT-W-NEW"]


def test_operation_details_and_contract_validation(client, seeded_env):
    env = seeded_env
    fh = env["field_headers"]
    main = {
        "operation_kind": "RECEIPT", "operation_subtype": "RAILWAY_RECEIPT", "operation_date": date.today().isoformat(),
        "depot_id": env["depot"]["id"], "contractor_id": env["contractor"]["id"], "contract_id": env["contract"]["id"],
        "commodity_id": env["commodity"]["id"], "railway_siding_id": env["siding"]["id"], "expected_bags": 600,
        "expected_weight_mt": "30.1234", "variety": "Fixture wheat", "crop_year": "2026–27", "planned_wagons": 1,
        "consignor": "Fixture consignor", "consignee": "Fixture consignee", "railway_receipt_number": "RR-FIXTURE",
        "rake_number": "FIXTURE-DETAILS", "railway_station": "Test siding", "remarks": "Fixture only",
        "placement_datetime": f"{date.today().isoformat()}T10:45:00+05:30",
    }
    url = "/api/v1/operations"
    assert client.post(url, headers=env["admin_headers"], json={**main, "contract_id": 99999}).status_code == 400
    assert client.post(url, headers=env["admin_headers"], json={**main, "operation_subtype": "RAILWAY_DISPATCH"}).status_code == 400
    assert client.post(url, headers=env["admin_headers"], json={**main, "rake_number": ""}).status_code == 400
    out = client.post(url, headers=env["admin_headers"], json=main)
    assert out.status_code == 201, out.text
    saved = client.get(f"{url}/{out.json()['id']}", headers=fh).json()
    assert (saved["consignee"], saved["railway_receipt_number"], saved["rakes"][0]["placement_datetime"]) == (
        "Fixture consignee", "RR-FIXTURE", f"{date.today().isoformat()}T05:15:00")
    assert Decimal(saved["expected_weight_mt"]) == Decimal("30.1234")
    issue = {key: value for key, value in main.items() if key not in (
        "consignor", "consignee", "railway_receipt_number", "rake_number", "railway_station", "placement_datetime")}
    issue.update(operation_kind="ISSUE", operation_subtype="ROAD_DISPATCH", destination="Fixture destination",
                 movement_order_number="MO-FIXTURE", release_order_number="RO-FIXTURE", planned_trucks=3)
    out = client.post(url, headers=env["admin_headers"], json=issue)
    assert out.status_code == 201, out.text
    assert out.json()["planned_trucks"] == 3 and out.json()["release_order_number"] == "RO-FIXTURE"


def test_master_attendance_and_register_endpoints(client, seeded_env):
    env = seeded_env
    ah, fh = env["admin_headers"], env["field_headers"]
    op = create_operation(client, env)
    ops = f"/api/v1/operations/{op['id']}"
    assert client.get(ops + "/live-monitor", headers=fh).json() == []
    for url in ("/api/v1/bills", "/api/v1/workslips"):
        assert client.get(url, headers=ah).json() == []
        assert client.get(url, headers=fh).status_code == 403
    assert client.get("/api/v1/masters/commodities", headers=fh).json()[0]["code"] == "WHEAT"
    assert client.get("/api/v1/masters/contractors", headers=fh).json()[0]["code"] == "CTR01"
    activity = {"code": "AUDIT-CUSTOM", "name": "Test authorized work", "category": "BOTH"}
    assert client.post("/api/v1/masters/activity-types", headers=fh, json=activity).status_code == 403
    assert client.post("/api/v1/masters/activity-types", headers=ah, json=activity).status_code == 201
    gang = client.post("/api/v1/labour/gangs", headers=fh, json={
        "gang_code": "AUDIT-LG", "gang_name": "Fixture gang", "contractor_id": env["contractor"]["id"],
    }).json()
    labourer = client.post("/api/v1/labour/labourers", headers=fh, json={
        "labour_code": "AUDIT-LR", "full_name": "Fixture worker", "contractor_id": env["contractor"]["id"],
        "current_gang_id": gang["id"],
    }).json()
    assert client.get("/api/v1/labour/gangs", headers=fh).json()[0]["gang_code"] == "AUDIT-LG"
    assert client.get("/api/v1/labour/labourers", headers=fh, params={"gang_id": gang["id"]}).json()[0]["labour_code"] == "AUDIT-LR"
    payload = {"labourer_id": labourer["id"], "gang_id": gang["id"], "shift": "DAY",
               "attendance_date": date.today().isoformat(), "status": "HALF_DAY"}
    att = client.post("/api/v1/labour/attendance", headers=fh, json=payload)
    assert att.status_code == 201 and not att.json()["updated"]
    again = client.post("/api/v1/labour/attendance", headers=fh, json={**payload, "status": "PRESENT"})
    assert again.status_code == 201 and again.json() == {"id": att.json()["id"], "updated": True}
