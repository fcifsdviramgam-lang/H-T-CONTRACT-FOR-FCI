"""Synthetic dispatch-centre layout; no uploaded operational workbook is committed."""
import importlib.util
import io
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import HTTPException
from openpyxl import Workbook

from app.models import Operation, RailwayWagon, PhysicalMovement, HandlingTransaction
from app.services.dispatch_sheet import read_dispatch_sheet
from .test_receipt_dispatch_sheet import payload, post_receipt


def fci_workbook(*, cache=True, bad_total=False, wrong_count=False, duplicate=False, second_statement=False):
    book = Workbook()
    book.active.title = "Cover Letter"
    book.active.append(["Dispatch documents"])
    s = book.create_sheet("Wagon Statement")
    s["A11"] = "NO. OF WAGONS IN THIS RR"
    s["D11"] = 3 if wrong_count else 2
    s["L12"] = "(Weight in Qtls. Kg)"
    s["A14"], s["C14"], s["J14"], s["N14"] = "S. No.", "Wagon No.", "TOTAL", "MADE UP BAGS"
    s.merge_cells("A14:A15")
    s.merge_cells("C14:C15")
    s.merge_cells("J14:L14")
    for col, value in {"D": "BAGS", "E": "GROSS WEIGHT", "F": "NET WEIGHT", "G": "BAGS",
                       "H": "GROSS WEIGHT", "I": "NET WEIGHT", "J": "BAGS", "K": "GROSS WEIGHT", "L": "NET WEIGHT"}.items():
        s[f"{col}15"] = value
    for r, wagon, bags, madeup in [(16, "QA 00101", 1274, 0), (17, "QA 00101" if duplicate else "QA 00102", 1281, 3)]:
        s[f"A{r}"] = r - 15
        s[f"C{r}"] = wagon
        s[f"G{r}"], s[f"J{r}"], s[f"N{r}"] = bags, bags, madeup
        s[f"K{r}"] = 635
        s[f"L{r}"] = f"=K{r}-G{r}*0.0058"
    s["A18"], s["J18"], s["L18"], s["N18"] = "TOTAL", "=SUM(J16:J17)", "=SUM(L16:L17)", "=SUM(N16:N17)"
    s["B21"] = "Dispatch remarks and signatures"
    if second_statement:
        book.copy_worksheet(s).title = "Other Wagon Statement"
    iccs = book.create_sheet("ICCS DOC")
    iccs.append(["Wagon No.", "TOTAL NO. OF BAGS", "WEIGHT (in MT)"])
    iccs.append(["= 'Wagon Statement'!C16", "='Wagon Statement'!J16", "='Wagon Statement'!K16/10"])
    book.active = book.sheetnames.index("ICCS DOC")
    stream = io.BytesIO()
    book.save(stream)
    book.close()
    if not cache:
        return stream.getvalue()
    # openpyxl writes formulas without caches. Supply saved Excel results as a real workbook does.
    cached = {"L16": "627.6108", "L17": "627.5702", "J18": "2555",
              "L18": "999" if bad_total else "1255.1810", "N18": "3"}
    output = io.BytesIO()
    with ZipFile(io.BytesIO(stream.getvalue())) as source, ZipFile(output, "w", ZIP_DEFLATED) as target:
        for member in source.infolist():
            data = source.read(member.filename)
            if member.filename == "xl/worksheets/sheet2.xml":
                root = ET.fromstring(data)
                ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
                for cell in root.findall(".//s:c", ns):
                    if cell.attrib["r"] in cached:
                        cell.find("s:v", ns).text = cached[cell.attrib["r"]]
                data = ET.tostring(root)
            target.writestr(member, data)
    return output.getvalue()


def test_fci_detects_wagon_statement_uses_net_and_includes_madeup():
    wagons, report = read_dispatch_sheet(fci_workbook(), "dispatch.xlsx")
    assert report["source_sheet"] == "Wagon Statement"
    assert report["source_weight_unit"] == "quintals"
    assert report["weight_basis"] == "Net weight"
    assert report["ready"] == 2 and report["invalid"] == 0
    assert report["original_bags"] == 2555 and report["made_up_bags"] == 3
    assert report["total_bags"] == 2558
    assert Decimal(report["total_weight_mt"]) == Decimal("125.51810")
    assert wagons[0]["expected_weight_mt"] == Decimal("62.76108")
    assert wagons[1]["expected_bags"] == 1284
    assert report["uses_saved_formula_values"] is True


def test_fci_receipt_persists_exact_weights_and_bag_totals(client, seeded_env, db_session):
    saved = post_receipt(client, seeded_env["admin_headers"], payload(seeded_env), fci_workbook())
    assert saved.status_code == 201, saved.text
    op = saved.json()
    assert op["expected_bags"] == 2558
    assert Decimal(op["expected_weight_mt"]) == Decimal("125.51810")
    wagons = db_session.query(RailwayWagon).filter_by(operation_id=op["id"]).order_by(RailwayWagon.id).all()
    assert wagons[0].expected_weight_mt == Decimal("62.76108")
    assert sum(w.expected_weight_mt for w in wagons) == Decimal(op["expected_weight_mt"])
    assert wagons[1].expected_bags == 1284 and "made-up bags: 3" in wagons[1].remarks


def test_existing_receipt_import_accepts_original_dispatch_workbook(client, seeded_env, db_session):
    auth = seeded_env["field_headers"]
    created = client.post("/api/v1/operations", headers=seeded_env["admin_headers"], json=payload(seeded_env, expected_bags=1000))
    assert created.status_code == 201
    op_id = created.json()["id"]
    path = f"/api/v1/operations/{op_id}/wagons/import-excel"
    content = fci_workbook()
    def upload(preview):
        return client.post(path, headers=auth, data={"preview": str(preview).lower()}, files={"file": ("centre-dispatch.xlsx", content)})
    trial = upload(True)
    assert trial.status_code == 200, trial.text
    assert trial.json()["ready"] == 2 and trial.json()["source_sheet"] == "Wagon Statement"
    assert trial.json()["total_bags"] == 2558 and trial.json()["weight_basis"] == "Net weight"
    assert trial.json()["receipt_totals_updated"] is False
    assert db_session.query(RailwayWagon).count() == 0
    assert db_session.get(Operation, op_id).expected_bags == 1000
    imported = upload(False)
    assert imported.status_code == 200, imported.text
    assert imported.json()["imported"] == 2 and imported.json()["receipt_totals_updated"] is True
    detail = client.get(f"/api/v1/operations/{op_id}", headers=auth).json()
    assert detail["expected_bags"] == 2558 and detail["planned_wagons"] == 2
    assert Decimal(detail["expected_weight_mt"]) == Decimal("125.51810")
    assert detail["rakes"][0]["total_wagons"] == 2
    assert upload(True).json()["ready"] == 0
    assert all(r["status"] == "duplicate" for r in upload(True).json()["rows"])
    assert upload(False).status_code == 400
    assert db_session.query(RailwayWagon).count() == 2
    assert db_session.query(PhysicalMovement).count() == db_session.query(HandlingTransaction).count() == 0


def test_existing_receipt_dispatch_import_blocks_conflicts_then_skips_matching_wagons(client, seeded_env, db_session):
    auth = seeded_env["field_headers"]
    created = client.post("/api/v1/operations", headers=seeded_env["admin_headers"], json=payload(seeded_env))
    op_id = created.json()["id"]
    prior = RailwayWagon(operation_id=op_id, commodity_id=seeded_env["commodity"]["id"], wagon_number="QA 00101",
                         expected_bags=100, expected_weight_mt=Decimal("1"), balance_bags=100)
    db_session.add(prior)
    db_session.commit()
    path = f"/api/v1/operations/{op_id}/wagons/import-excel"
    def upload(preview):
        return client.post(path, headers=auth, data={"preview": str(preview).lower()}, files={"file": ("centre.xlsx", fci_workbook())})
    trial = upload(True)
    assert trial.status_code == 200 and trial.json()["invalid"] == 1
    assert "already exists with different" in trial.json()["rows"][0]["detail"]
    assert upload(False).status_code == 400
    assert prior.expected_bags == 100 and db_session.query(RailwayWagon).count() == 1
    prior.expected_bags, prior.expected_weight_mt, prior.balance_bags = 1274, Decimal("62.76108"), 1274
    db_session.commit()
    trial = upload(True).json()
    assert trial["ready"] == 1 and trial["invalid"] == 0
    assert [r["status"] for r in trial["rows"]] == ["duplicate", "ready"]
    assert upload(False).status_code == 200
    assert db_session.get(Operation, op_id).expected_bags == 2558
    assert db_session.query(RailwayWagon).count() == 2
    db_session.get(Operation, op_id).is_locked = True
    db_session.commit()
    assert upload(True).status_code == 403


@pytest.mark.parametrize("changes", [{"cache": False}, {"duplicate": True}])
def test_fci_invalid_rows_block_creation(changes, client, seeded_env, db_session):
    content = fci_workbook(**changes)
    _, report = read_dispatch_sheet(content, "dispatch.xlsx")
    assert report["invalid"] > 0
    saved = post_receipt(client, seeded_env["admin_headers"], payload(seeded_env), content)
    assert saved.status_code == 400
    assert db_session.query(Operation).count() == db_session.query(RailwayWagon).count() == 0


@pytest.mark.parametrize("changes,detail", [
    ({"bad_total": True}, "total does not match"),
    ({"wrong_count": True}, "wagon count does not match"),
    ({"second_statement": True}, "More than one consolidated"),
])
def test_fci_rejects_mismatched_totals_or_ambiguous_statements(changes, detail):
    with pytest.raises(HTTPException) as exc:
        read_dispatch_sheet(fci_workbook(**changes), "dispatch.xlsx")
    assert exc.value.status_code == 400 and detail in exc.value.detail


def test_postgres_weight_migration_preserves_integer_capacity_and_adds_precision():
    path = Path(__file__).parents[1] / "alembic/versions/0002_dispatch_weight_precision.py"
    spec = importlib.util.spec_from_file_location("dispatch_precision_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    output = io.StringIO()
    context = MigrationContext.configure(dialect_name="postgresql", opts={"as_sql": True, "output_buffer": output})
    with Operations.context(context):
        migration.upgrade()
    for table in ("operations", "railway_wagons"):
        assert f"ALTER TABLE {table} ALTER COLUMN expected_weight_mt TYPE NUMERIC(15, 5)" in output.getvalue()
