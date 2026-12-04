from datetime import date
from decimal import Decimal
from io import BytesIO
from openpyxl import Workbook, load_workbook

from app.models import AuditLog, Operation, RailwayWagon


HEADERS = ("wagon_number", "wagon_type", "expected_bags", "expected_weight_mt", "remarks")


def make_sheet(*rows):
    book = Workbook()
    book.active.append(HEADERS)
    for row in rows:
        book.active.append(row)
    stream = BytesIO()
    book.save(stream)
    book.close()
    return stream.getvalue()


def test_wagon_preview_is_read_only_and_import_is_safe(client, db_session, seeded_env):
    auth = seeded_env["field_headers"]
    op = client.post("/api/v1/operations", headers=seeded_env["admin_headers"], json={
        "operation_kind": "RECEIPT", "operation_subtype": "RAILWAY_RECEIPT",
        "operation_date": date.today().isoformat(), "depot_id": seeded_env["depot"]["id"],
        "contractor_id": seeded_env["contractor"]["id"], "contract_id": seeded_env["contract"]["id"],
        "commodity_id": seeded_env["commodity"]["id"], "rake_number": "FIXTURE-RAKE",
        "expected_bags": 250
    })
    assert op.status_code == 201, op.text
    op_id = op.json()["id"]
    base = f"/api/v1/operations/{op_id}/wagons"

    assert client.get(base + "/import-template").status_code == 401
    template = client.get(base + "/import-template", headers=auth)
    assert template.status_code == 200
    book = load_workbook(BytesIO(template.content))
    assert tuple(c.value for c in list(book.active.rows)[0]) == HEADERS
    assert book.active.column_dimensions["A"].number_format == "@"
    book.close()

    def import_file(content, preview):
        return client.post(base + "/import-excel", headers=auth,
                           data={"preview": str(preview).lower()},
                           files={"file": ("fixture.xlsx", content)})

    good_row = ("00123456789", "BCN", 120, "6.6667", "")
    valid = make_sheet(good_row, ("w-02", "BCN", 130, 6.5, None),
                       ("W-02", "BCN", 999, 50, None))
    trial = import_file(valid, True)
    assert trial.status_code == 200, trial.text
    assert trial.json()["imported"] == 0
    assert [row["status"] for row in trial.json()["rows"]] == ["ready", "ready", "duplicate"]
    assert db_session.query(RailwayWagon).count() == 0

    mixed = make_sheet(good_row, ("W-BAD", None, "3.5", 1, None),
                       ("W-FORMULA", None, "=4+6", 1, None))
    assert import_file(mixed, True).json()["invalid"] == 2
    assert import_file(mixed, False).status_code == 400
    assert import_file(b"not a workbook", False).status_code == 400
    assert db_session.query(RailwayWagon).count() == 0

    saved = import_file(valid, False)
    assert saved.status_code == 200, saved.text
    assert saved.json()["imported"] == 2
    assert import_file(valid, True).json()["ready"] == 0
    assert import_file(valid, False).status_code == 400
    wagon = db_session.query(RailwayWagon).filter_by(wagon_number="00123456789").one()
    assert wagon.operation_id == op_id and wagon.rake_id
    assert wagon.expected_bags == 120 and wagon.balance_bags == 120 and wagon.actual_bags == 0
    assert wagon.expected_weight_mt == Decimal("6.6667")
    other = db_session.query(RailwayWagon).filter_by(wagon_number="W-02").one()
    assert other.expected_bags == 130
    assert db_session.query(AuditLog).filter_by(action="WAGON_EXCEL_IMPORTED").count() == 2
    db_session.get(Operation, op_id).is_locked = True
    db_session.commit()
    assert import_file(make_sheet(("W-03", None, 50, 2.5, None)), False).status_code == 403
    assert db_session.query(RailwayWagon).count() == 2
