import json
from datetime import date
from decimal import Decimal
from io import BytesIO

import pytest
from fastapi import HTTPException
from openpyxl import Workbook, load_workbook

from app.models import AuditLog, Operation, RailwayWagon, RailwayRake, HandlingTransaction, PhysicalMovement
from app.services.dispatch_sheet import read_dispatch_sheet


def sheet(rows, headers=("Wagon Number", "Bags", "Weight MT"), title=False):
    book = Workbook()
    if title:
        book.active.append(["Dispatch from origin depot"])
        book.active.append([])
    book.active.append(headers)
    for row in rows:
        book.active.append(row)
    stream = BytesIO()
    book.save(stream)
    book.close()
    return stream.getvalue()


def payload(env, **changes):
    return dict(operation_kind="RECEIPT", operation_subtype="RAILWAY_RECEIPT",
                operation_date=date.today().isoformat(), depot_id=env["depot"]["id"],
                contractor_id=env["contractor"]["id"], contract_id=env["contract"]["id"],
                commodity_id=env["commodity"]["id"], rake_number="DISPATCH-RAKE",
                idempotency_key="dispatch-fixture-01", **changes)


def post_receipt(client, auth, details, content):
    return client.post("/api/v1/operations/receipt-with-dispatch-sheet", headers=auth,
                       data={"payload": json.dumps(details)}, files={"file": ("dispatch.xlsx", content)})


def test_preview_create_receipt_then_assign_imported_wagon_to_gang_and_truck(client, seeded_env, db_session):
    auth = seeded_env["field_headers"]
    template = client.get("/api/v1/operations/dispatch-sheet/template", headers=auth)
    assert template.status_code == 200
    book = load_workbook(BytesIO(template.content))
    assert [c.value for c in next(book.active.rows)] == ["Wagon Number", "Bags", "Weight MT", "Wagon Type", "Remarks"]
    book.close()
    content = sheet([("00123456789", 120, "6.6667"), ("W-02", 130, "6.5000")], title=True)
    preview = client.post("/api/v1/operations/dispatch-sheet/preview", headers=auth,
                          files={"file": ("dispatch.xlsx", content)})
    assert preview.status_code == 200, preview.text
    assert preview.json()["ready"] == 2 and preview.json()["invalid"] == 0
    assert preview.json()["total_bags"] == 250
    assert Decimal(preview.json()["total_weight_mt"]) == Decimal("13.1667")
    assert preview.json()["rows"][0]["wagon_number"] == "00123456789"
    assert db_session.query(Operation).count() == db_session.query(RailwayWagon).count() == 0

    details = payload(seeded_env, expected_bags=999, expected_weight_mt="999", planned_wagons=999)
    saved = post_receipt(client, seeded_env["admin_headers"], details, content)
    assert saved.status_code == 201, saved.text
    op = saved.json()
    assert op["expected_bags"] == 250 and op["planned_wagons"] == 2
    assert Decimal(op["expected_weight_mt"]) == Decimal("13.1667")
    assert op["rakes"][0]["total_wagons"] == 2
    wagons = client.get(f'/api/v1/operations/{op["id"]}/wagons', headers=auth).json()
    assert [w["wagon_number"] for w in wagons] == ["00123456789", "W-02"]
    assert all(w["rake_id"] == op["rakes"][0]["id"] and w["actual_bags"] == 0 for w in wagons)
    assert Decimal(wagons[0]["expected_weight_mt"]) == Decimal("6.6667")
    retried = post_receipt(client, seeded_env["admin_headers"], details, content)
    assert retried.status_code == 201 and retried.json()["id"] == op["id"]
    assert db_session.query(Operation).count() == 1 and db_session.query(RailwayWagon).count() == 2
    assert db_session.query(AuditLog).filter_by(action="WAGON_DISPATCH_IMPORTED").count() == 2

    gang = client.post("/api/v1/labour/gangs", headers=auth, json={
        "gang_code": "DISPATCH-GANG", "gang_name": "Receipt gang", "contractor_id": details["contractor_id"],
        "assigned_depot_id": details["depot_id"], "total_labour_count": 8,
    }).json()
    truck = client.post("/api/v1/trucks", headers=auth, json={
        "registration_number": "GJ00DS0001", "contractor_id": details["contractor_id"],
    }).json()
    assigned = client.post(f'/api/v1/operations/{op["id"]}/receipt-wagon-assignments', headers=auth, json={
        "wagon_id": wagons[0]["id"], "gang_id": gang["id"], "truck_id": truck["id"], "planned_bags": 120,
        "activity_type_id": seeded_env["activities"]["DIRECT_WAGON_TO_TRUCK"],
    })
    assert assigned.status_code == 201, assigned.text
    live = client.get(f'/api/v1/operations/{op["id"]}/live-monitor', headers=auth).json()
    assert len(live) == 1 and live[0]["planned_bags"] == 120
    assert db_session.query(HandlingTransaction).count() == db_session.query(PhysicalMovement).count() == 0


@pytest.mark.parametrize("rows", [
    [("W-01", 10, 0.5), ("w-01", 20, 1)],
    [("W-01", 10, 0.5), ("W-02", "3.5", 1)],
    [("W-01", 10, 0.5), ("W-02", 5, "=1+1")],
    [("W-01", 10, 0.5), ("W-02", 5, None)],
])
def test_invalid_dispatch_cannot_leave_partial_receipt(rows, client, seeded_env, db_session):
    content = sheet(rows)
    assert post_receipt(client, seeded_env["admin_headers"], payload(seeded_env), content).status_code == 400
    assert db_session.query(Operation).count() == db_session.query(RailwayWagon).count() == db_session.query(RailwayRake).count() == 0


def test_dispatch_permissions_and_transaction_rollback(client, seeded_env, db_session, monkeypatch):
    import app.routers.operations as operations
    content = sheet([("W-01", 10, 0.5), ("W-02", 20, 1)])
    auth = seeded_env["field_headers"]
    details = payload(seeded_env)
    assert post_receipt(client, {}, details, content).status_code == 401
    assert post_receipt(client, auth, {**details, "depot_id": 99999}, content).status_code == 403
    assert post_receipt(client, seeded_env["admin_headers"], {**details, "operation_kind": "ISSUE"}, content).status_code == 400
    assert post_receipt(client, seeded_env["admin_headers"], {**details, "contract_id": 99999}, content).status_code == 400
    assert db_session.query(Operation).count() == 0

    original = operations.write_audit_log
    def fail_after_wagon_insert(*args, **kwargs):
        if kwargs.get("action") == "WAGON_DISPATCH_IMPORTED":
            raise RuntimeError("Simulated insert failure")
        return original(*args, **kwargs)
    monkeypatch.setattr(operations, "write_audit_log", fail_after_wagon_insert)
    with pytest.raises(RuntimeError, match="Simulated insert failure"):
        post_receipt(client, seeded_env["admin_headers"], details, content)
    assert db_session.query(Operation).count() == db_session.query(RailwayWagon).count() == 0
    assert db_session.query(AuditLog).filter_by(action="OPERATION_CREATED").count() == 0


def test_dispatch_accepts_aliases_extra_columns_and_explicit_kg():
    values, report = read_dispatch_sheet(sheet([(1, "00123456789", 125, 6250, "BCN")],
        headers=("S No", "Wagon No.", "No. of Bags", "Net Weight (KG)", "Wagon Type"), title=True), "source.xlsx")
    assert report["invalid"] == 0 and report["total_bags"] == 125
    assert values[0]["expected_weight_mt"] == Decimal("6.25")
    assert values[0]["wagon_number"] == "00123456789"


def test_dispatch_uses_first_sheet_even_when_another_sheet_is_active():
    book = Workbook()
    book.active.append(("Wagon Number", "Bags", "Weight MT"))
    book.active.append(("W-01", 20, 1))
    book.create_sheet("Summary").append(("Not the wagon sheet",))
    book.active = 1
    stream = BytesIO()
    book.save(stream)
    book.close()
    values, _ = read_dispatch_sheet(stream.getvalue(), "dispatch.xlsx")
    assert values[0]["wagon_number"] == "W-01"


@pytest.mark.parametrize("content,name", [
    (b"not an excel file", "dispatch.xlsx"),
    (sheet([("W-01", 5, 1)], headers=("Wagon Number", "Bags", "Weight")), "ambiguous.xlsx"),
    (sheet([]), "empty.xlsx"),
    (sheet([("W-01", 5, 1)]), "dispatch.xls"),
    (sheet([(f"W-{i}", 5, 1) for i in range(501)]), "large.xlsx"),
])
def test_dispatch_rejects_unreadable_or_unsupported_sheets(content, name):
    with pytest.raises(HTTPException) as exc:
        read_dispatch_sheet(content, name)
    assert exc.value.status_code == 400
