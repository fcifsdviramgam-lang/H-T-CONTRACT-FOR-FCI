from datetime import datetime
from io import BytesIO
from zipfile import BadZipFile

import pytest
from fastapi import HTTPException
from openpyxl import Workbook, load_workbook

from app.models import AuditLog, GangMember, Labourer, LabourGang, User
from app.routers.labour_import import COLUMNS, _labour_values, _sheet_rows


def workbook(*rows, headers=COLUMNS, title=False):
    book = Workbook()
    if title:
        book.active.append(["Labour details"])
        book.active.append([])
    book.active.append(headers)
    for row in rows:
        book.active.append(row)
    stream = BytesIO()
    book.save(stream)
    book.close()
    return stream.getvalue()


def gang(client, env, code="IMP-G1", depot=None):
    result = client.post("/api/v1/labour/gangs", headers=env["admin_headers"], json={
        "gang_code": code, "gang_name": "Import gang", "contractor_id": env["contractor"]["id"],
        "assigned_depot_id": depot or env["depot"]["id"], "total_labour_count": 12,
    })
    assert result.status_code == 201
    return result.json()


def upload(client, env, content, *, preview=True, gid=None, headers=None, cid=None, filename="labour.xlsx"):
    data = {"contractor_id": str(cid if cid is not None else env["contractor"]["id"]), "preview": str(preview).lower()}
    if gid is not None:
        data["gang_id"] = str(gid)
    return client.post("/api/v1/labour/labourers/import-excel", headers=headers if headers is not None else env["field_headers"],
                       data=data, files={"file": (filename, content)})


def test_preview_imports_labour_details_memberships_and_refreshes_gang_counts(client, seeded_env, db_session):
    env = seeded_env
    first, second = gang(client, env), gang(client, env, "IMP-G2")
    template = client.get("/api/v1/labour/labourers/import-template", headers=env["field_headers"])
    assert template.status_code == 200
    book = load_workbook(BytesIO(template.content))
    assert tuple(c.value for c in next(book.active.rows)) == COLUMNS
    assert book.active.column_dimensions["A"].number_format == book.active.column_dimensions["C"].number_format == "@"
    book.close()
    content = workbook(
        ("00123", "Test Worker One", "09000000001", "handling labour", datetime(2026, 6, 1), None, "Fixture"),
        ("test-02", "परीक्षण श्रमिक", "+91 9000000002", "WEIGHER", "02/06/2026", "IMP-G2", None),
        ("TEST-02", "Repeated ID", None, None, None, None, None),
    )
    trial = upload(client, env, content, gid=first["id"])
    assert trial.status_code == 200, trial.text
    assert [r["status"] for r in trial.json()["rows"]] == ["ready", "ready", "duplicate"]
    assert trial.json()["rows"][0]["mobile_number"] == "09000000001"
    assert trial.json()["rows"][0]["joining_date"] == "2026-06-01"
    assert db_session.query(Labourer).count() == db_session.query(GangMember).count() == 0
    assert db_session.get(LabourGang, first["id"]).total_labour_count == 12
    saved = upload(client, env, content, preview=False, gid=first["id"])
    assert saved.status_code == 200, saved.text
    assert saved.json()["imported"] == 2
    labourers = client.get("/api/v1/labour/labourers", headers=env["field_headers"]).json()
    assert len(labourers) == 2
    one = next(l for l in labourers if l["labour_code"] == "00123")
    assert one["mobile_number"] == "09000000001" and one["current_gang_id"] == first["id"]
    assert one["category"] == "HANDLING_LABOUR"
    assert db_session.query(GangMember).count() == 2
    assert db_session.get(LabourGang, first["id"]).total_labour_count == db_session.get(LabourGang, second["id"]).total_labour_count == 1
    assert db_session.query(AuditLog).filter_by(action="LABOURER_IMPORTED").count() == 2
    assert upload(client, env, content, gid=first["id"]).json()["ready"] == 0
    assert upload(client, env, content, preview=False, gid=first["id"]).status_code == 400
    assert db_session.query(Labourer).count() == 2
    attendance = client.post("/api/v1/labour/attendance/bulk", headers=env["field_headers"], json={
        "attendance_date": "2026-12-04", "shift": "DAY", "gang_id": first["id"], "status": "PRESENT",
    })
    assert attendance.status_code == 201 and attendance.json()["marked_count"] == 1


def test_invalid_rows_block_entire_import_and_existing_labourers_are_unchanged(client, seeded_env, db_session):
    env = seeded_env
    existing = Labourer(labour_code="EXISTING", full_name="Original Name", contractor_id=env["contractor"]["id"])
    db_session.add(existing)
    db_session.commit()
    content = workbook(
        ("EXISTING", "Replacement Name", None, None, None, None, None),
        ("NEW-01", "Valid Name", None, None, None, None, None),
        ("BAD-01", 42, None, None, None, None, None),
        ("BAD-02", "Bad phone", "not a phone", None, None, None, None),
        ("BAD-03", "Bad date", None, None, "not a date", None, None),
        ("BAD-04", "Unknown gang", None, None, None, "NOT-A-GANG", None),
        ("BAD-05", "Formula", "=1234567890", None, None, None, None),
    )
    report = upload(client, env, content)
    assert report.status_code == 200 and report.json()["ready"] == 1 and report.json()["invalid"] == 5
    assert report.json()["rows"][0]["status"] == "duplicate"
    assert upload(client, env, content, preview=False).status_code == 400
    assert db_session.query(Labourer).count() == 1 and existing.full_name == "Original Name"


def test_labour_import_requires_module_access_and_respects_gang_depot_scope(client, seeded_env, db_session):
    env = seeded_env
    content = workbook(("NEW-01", "Test Worker", None, None, None, None, None))
    assert upload(client, env, content, headers={}).status_code == 401
    assert upload(client, env, content, cid=999999).status_code == 400
    other = client.post("/api/v1/masters/depots", headers=env["admin_headers"], json={"code": "OTHER", "name": "Other depot"}).json()
    outside = gang(client, env, "OUTSIDE-GANG", depot=other["id"])
    assert upload(client, env, content, gid=outside["id"]).status_code == 400
    row_scoped = workbook(("NEW-01", "Test Worker", None, None, None, "OUTSIDE-GANG", None))
    assert upload(client, env, row_scoped).json()["invalid"] == 1
    assert upload(client, env, row_scoped, preview=False).status_code == 400
    assert upload(client, env, row_scoped, headers=env["admin_headers"]).json()["ready"] == 1
    siding = client.post("/api/v1/masters/sidings", headers=env["admin_headers"], json={
        "code": "OTHER-SIDING", "name": "Other siding", "station_name": "Other station", "depot_id": other["id"],
    }).json()
    scoped_gang = db_session.get(LabourGang, outside["id"])
    scoped_gang.assigned_depot_id = None
    scoped_gang.assigned_siding_id = siding["id"]
    db_session.commit()
    assert upload(client, env, content, gid=outside["id"]).status_code == 400
    assert upload(client, env, row_scoped).json()["invalid"] == 1
    field = db_session.get(User, env["field_user"]["id"])
    field.module_permissions = ["issue"]
    db_session.commit()
    assert upload(client, env, content).status_code == 403
    assert client.get("/api/v1/labour/labourers/import-template", headers=env["field_headers"]).status_code == 403
    assert db_session.query(Labourer).count() == 0


def test_labour_import_rolls_back_memberships_and_counts_on_failure(client, seeded_env, db_session, monkeypatch):
    import app.routers.labour_import as importer
    env = seeded_env
    target = gang(client, env)
    content = workbook(("NEW-01", "Test Worker", None, None, None, None, None))
    def fail(*args, **kwargs):
        raise RuntimeError("Simulated labour import failure")
    monkeypatch.setattr(importer, "write_audit_log", fail)
    with pytest.raises(RuntimeError, match="Simulated labour import failure"):
        upload(client, env, content, gid=target["id"], preview=False)
    assert db_session.query(Labourer).count() == db_session.query(GangMember).count() == 0
    assert db_session.get(LabourGang, target["id"]).total_labour_count == 12


def test_labour_headers_accept_common_names_and_title_rows():
    content = workbook(("00007", "Test Name", "09000000001", "2026-05-04", "Ignored"),
                       headers=("Labour ID", "Name", "Mobile", "Date of Joining", "Extra Column"), title=True)
    rows = list(_sheet_rows(content))
    assert len(rows) == 1 and rows[0][0] == 4
    values = _labour_values({key: c.value for key, c in rows[0][1].items()})
    assert values["labour_code"] == "00007" and values["joining_date"].isoformat() == "2026-05-04"


@pytest.mark.parametrize("content,expected", [
    (b"invalid workbook", BadZipFile), (workbook(), HTTPException),
    (workbook(("x", "name"), headers=("Wrong ID", "Wrong Name")), HTTPException),
    (workbook(*[(f"L{i}", "Test Worker", None, None, None, None, None) for i in range(501)]), HTTPException),
])
def test_labour_rejects_invalid_or_oversized_workbooks(content, expected):
    with pytest.raises(expected) as exc:
        list(_sheet_rows(content))
    if isinstance(exc.value, HTTPException):
        assert exc.value.status_code == 400
