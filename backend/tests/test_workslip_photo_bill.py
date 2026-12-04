from datetime import date
from decimal import Decimal
from io import BytesIO
import shutil

from PIL import Image, ImageDraw, ImageFont
import pytest

from app.models import AuditLog, Bill, BillWorkslipLink, Contract, Payment
from app.services.workslip_photo import workslip_references


def make_workslip_photo(number: str) -> bytes:
    image = Image.new("RGB", (1300, 440), "white")
    draw = ImageDraw.Draw(image)
    draw.text((45, 30), "FCI CONTRACT WORKSLIP", fill="black", font=ImageFont.load_default(size=62))
    draw.text((45, 155), number, fill="black", font=ImageFont.load_default(size=80))
    draw.text((45, 295), "Printed Total INR 999999", fill="black", font=ImageFont.load_default(size=56))
    content = BytesIO()
    image.save(content, format="PNG")
    return content.getvalue()


def seed_workslip(client, env):
    fh, ah = env["field_headers"], env["admin_headers"]
    today = date.today().isoformat()
    context = {
        "depot_id": env["depot"]["id"], "contractor_id": env["contractor"]["id"],
        "contract_id": env["contract"]["id"],
    }
    result = client.post("/api/v1/operations", headers=env["admin_headers"], json={
        **context, "operation_kind": "RECEIPT", "operation_subtype": "RAILWAY_RECEIPT",
        "operation_date": today, "commodity_id": env["commodity"]["id"], "expected_bags": 600,
    })
    assert result.status_code == 201, result.text
    op = result.json()["id"]
    transaction = client.post("/api/v1/operations/transactions", headers=fh, json={
        "operation_id": op, "transaction_date": today, "source_location": "Wagon", "destination_location": "Platform",
        "activity_type_id": env["activities"]["PILLING"], "planned_bags": 600, "actual_bags": 600,
        "record_physical_movement": False,
    })
    assert transaction.status_code == 201, transaction.text
    approval = client.post(f"/api/v1/operations/{op}/workflow", headers=ah, json={"action": "APPROVED"})
    assert approval.status_code == 200, approval.text
    ws = client.post("/api/v1/workslips/generate", headers=ah, json={
        **context, "workslip_date": today, "operation_id": op, "operation_kind": "RECEIPT",
    })
    assert ws.status_code == 201, ws.text
    return ws.json()


def test_references_are_constrained_to_workslip_numbers():
    assert workslip_references("INR 99999, ws – 2026 1203 - 00 01\nWS-20261203-0001\nXWS-20261203-0002") == ["WS-20261203-0001"]


@pytest.mark.skipif(not shutil.which("tesseract"), reason="Production installs real Tesseract in Docker")
def test_admin_scans_a_printed_workslip_photo_without_importing_amount(client, db_session, seeded_env):
    url = "/api/v1/bills/photo/scan"
    ah = seeded_env["admin_headers"]
    image = make_workslip_photo("WS-20261203-0001")
    photo = {"file": ("photo.png", image, "image/png")}
    assert client.post(url, files=photo).status_code == 401
    assert client.post(url, headers=seeded_env["field_headers"], files=photo).status_code == 403
    assert client.post(url, headers=ah, files={"file": ("bad.png", b"text", "image/png")}).status_code == 400
    result = client.post(url, headers=ah, files=photo)
    assert result.status_code == 200, result.text
    assert result.json() == {"references": ["WS-20261203-0001"]}
    assert db_session.query(Bill).count() == 0


def test_photo_draft_uses_approved_amounts_and_rechecks_changes(client, db_session, seeded_env):
    ah = seeded_env["admin_headers"]
    fh = seeded_env["field_headers"]
    ws = seed_workslip(client, seeded_env)
    number = ws["workslip_number"]
    review_url = "/api/v1/bills/photo/review"
    generate_url = "/api/v1/bills/photo/generate"

    def review(name=number, auth=ah):
        return client.get(review_url, params={"number": name}, headers=auth)

    assert review(auth=fh).status_code == 403
    assert review("PAPER-ONLY-017").status_code == 404
    assert review().status_code == 409
    assert db_session.query(Bill).count() == 0
    ok = client.post(f"/api/v1/workslips/{ws['id']}/status", headers=ah, json={"status": "APPROVED"})
    assert ok.status_code == 200, ok.text

    old = review()
    assert old.status_code == 200, old.text
    preview = old.json()
    assert preview["total_bags"] == 600
    assert preview["period_from"] == preview["period_to"] == date.today().isoformat()
    assert Decimal(preview["gross_amount"]) == Decimal("1500")
    payload = {"number": number, "review_key": preview["review_key"], "confirmed": True}
    assert client.post(generate_url, headers=fh, json=payload).status_code == 403
    assert client.post(generate_url, headers=ah, json={**payload, "confirmed": False}).status_code == 400
    contract = db_session.get(Contract, seeded_env["contract"]["id"])
    # Illustrative fixture withholding only, not a recommendation or real contract rate.
    contract.default_tds_percent = Decimal("2.000")
    db_session.commit()
    assert client.post(generate_url, headers=ah, json=payload).status_code == 409
    assert db_session.query(Bill).count() == 0

    current = review().json()
    payload["review_key"] = current["review_key"]
    result = client.post(generate_url, headers=ah, json=payload)
    assert result.status_code == 201, result.text
    bill = result.json()
    assert bill["status"] == "DRAFT"
    assert bill["workslip_numbers"] == [number]
    assert Decimal(bill["net_payable_amount"]) == Decimal(current["net_payable_amount"]) == Decimal("1470")
    assert client.post(generate_url, headers=ah, json=payload).status_code == 409
    assert review().status_code == 409
    assert db_session.query(Bill).count() == db_session.query(BillWorkslipLink).count() == 1
    assert db_session.query(Payment).count() == 0
    audit = db_session.query(AuditLog).filter_by(action="BILL_GENERATED").one()
    assert audit.updated_value["source"] == "WORKSLIP_PHOTO_REVIEW"
