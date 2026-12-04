from datetime import date, timedelta


def test_add_contract_and_select_it_for_receipt_and_issue(client, seeded_env):
    admin = seeded_env["admin_headers"]
    field = seeded_env["field_headers"]
    today = date.today()
    payload = {
        "contract_number": " FCI/FIXTURE/WORKORDER-102 ",
        "contractor_id": seeded_env["contractor"]["id"],
        "depot_id": seeded_env["depot"]["id"],
        "contract_type": "HTC",
        "commencement_date": today.isoformat(),
        "expiry_date": (today + timedelta(days=30)).isoformat(),
        "work_order_reference": "FIXTURE-WORKORDER-102",
    }
    path = "/api/v1/contracts"
    assert client.post(path, headers=field, json=payload).status_code == 403
    assert client.post(path, headers=admin, json={**payload, "contract_number": "  "}).status_code == 400
    assert client.post(path, headers=admin, json={**payload, "expiry_date": (today - timedelta(days=1)).isoformat()}).status_code == 400
    assert client.post(path, headers=admin, json={**payload, "depot_id": 2147483647}).status_code == 400
    saved = client.post(path, headers=admin, json=payload)
    assert saved.status_code == 201, saved.text
    assert client.post(path, headers=admin, json=payload).status_code == 409
    contract = next(c for c in client.get(path, headers=field).json() if c["id"] == saved.json()["id"])
    assert contract["contract_number"] == payload["contract_number"].strip()
    assert contract["depot_id"] == payload["depot_id"]
    assert contract["contractor_id"] == payload["contractor_id"]
    assert contract["work_order_reference"] == payload["work_order_reference"]
    assert client.get(f'{path}/{contract["id"]}/rates', headers=admin).json() == []

    for kind, subtype in (("RECEIPT", "RAILWAY_RECEIPT"), ("ISSUE", "RAILWAY_DISPATCH")):
        op = client.post("/api/v1/operations", headers=seeded_env["admin_headers"], json={
            "operation_kind": kind, "operation_subtype": subtype, "operation_date": today.isoformat(),
            "depot_id": contract["depot_id"], "contractor_id": contract["contractor_id"],
            "contract_id": contract["id"], "commodity_id": seeded_env["commodity"]["id"],
            "expected_bags": 200,
        })
        assert op.status_code == 201, op.text
        assert op.json()["contract_id"] == contract["id"]
