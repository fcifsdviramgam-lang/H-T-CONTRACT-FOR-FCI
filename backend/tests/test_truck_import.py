from io import BytesIO

from openpyxl import Workbook, load_workbook
from app.models import Truck, AuditLog


COLUMNS = ("registration_number", "truck_type", "capacity_mt", "capacity_bags", "document_validity_notes")


def workbook(*rows):
    book = Workbook()
    sheet = book.active
    sheet.append(COLUMNS)
    for row in rows:
        sheet.append(row)
    out = BytesIO()
    book.save(out)
    book.close()
    return out.getvalue()


def test_admin_previews_and_imports_trucks_without_overwriting(client, db_session, seeded_env):
    admin = seeded_env["admin_headers"]
    field = seeded_env["field_headers"]
    contractor = seeded_env["contractor"]["id"]

    def post(content, *, preview=True, headers=admin, cid=contractor, filename="trucks.xlsx"):
        return client.post("/api/v1/trucks/import-excel", headers=headers,
                           data={"contractor_id": str(cid), "preview": str(preview).lower()},
                           files={"file": (filename, content)})

    assert client.get("/api/v1/trucks/import-template", headers=field).status_code == 403
    template = client.get("/api/v1/trucks/import-template", headers=admin)
    assert template.status_code == 200
    book = load_workbook(BytesIO(template.content))
    assert tuple(c.value for c in list(book.active.rows)[0]) == COLUMNS
    book.close()
    valid = ("gj-02 zz 2424", "10-Wheeler", "17.250", 280, "Recorded in test")
    contents = workbook(valid, ("GJ02ZZ2424", None, 99, 999, None),
                        ("GJ02ZZ2425", None, "19.125", 350, None))
    assert post(contents, headers={}).status_code == 401
    assert post(contents, headers=field).status_code == 403
    assert post(contents, cid=0).status_code == 400
    assert post(b"not an xlsx").status_code == 400
    preview = post(contents)
    assert preview.status_code == 200, preview.text
    assert [r["status"] for r in preview.json()["rows"]] == ["ready", "duplicate", "ready"]
    assert db_session.query(Truck).count() == 0

    mixed = workbook(valid, ("GJ02ZZ2426", None, "=1+1", 200, None),
                     ("GJ02ZZ2427", None, "17.2345", 200, None))
    assert post(mixed).json()["invalid"] == 2
    assert post(mixed, preview=False).status_code == 400
    assert db_session.query(Truck).count() == 0

    committed = post(contents, preview=False)
    assert committed.status_code == 200, committed.text
    assert committed.json()["imported"] == 2
    selectable = client.get("/api/v1/trucks", headers=field).json()
    assert {item["registration_number"] for item in selectable} == {"GJ02ZZ2424", "GJ02ZZ2425"}
    assert post(contents).json()["ready"] == 0
    assert post(contents, preview=False).status_code == 400
    assert db_session.query(Truck).count() == 2
    first = db_session.query(Truck).filter_by(registration_number="GJ02ZZ2424").one()
    assert str(first.capacity_mt) == "17.250" and first.capacity_bags == 280
    assert db_session.query(AuditLog).filter_by(action="TRUCK_IMPORTED").count() == 2
