from app.models import RailwaySiding


def test_new_siding_requires_active_depot_and_is_available_for_receipt(client, seeded_env):
    admin = seeded_env["admin_headers"]
    field = seeded_env["field_headers"]
    path = "/api/v1/masters/sidings"
    payload = {"code": "NEW-SID", "name": "New receipt siding", "station_name": "New station"}
    assert client.post(path, headers=admin, json=payload).status_code == 422
    assert client.post(path, headers=admin, json={**payload, "depot_id": 999999}).status_code == 400
    payload["depot_id"] = seeded_env["depot"]["id"]
    assert client.post(path, headers=field, json=payload).status_code == 403
    saved = client.post(path, headers=admin, json=payload)
    assert saved.status_code == 201, saved.text
    assert saved.json()["depot_id"] == payload["depot_id"]
    listed = client.get(path, headers=field).json()
    assert saved.json() in listed
    contract = client.post("/api/v1/contracts", headers=admin, json={
        "contract_number": "NEW-SID-CONTRACT", "contract_type": "HTC",
        "contractor_id": seeded_env["contractor"]["id"], "depot_id": payload["depot_id"],
        "commencement_date": "2026-01-01", "expiry_date": "2027-12-31",
    }).json()
    op = client.post("/api/v1/operations", headers=seeded_env["admin_headers"], json={
        "operation_kind": "RECEIPT", "operation_subtype": "RAILWAY_RECEIPT",
        "operation_date": "2026-12-04", "depot_id": payload["depot_id"],
        "contractor_id": seeded_env["contractor"]["id"], "contract_id": contract["id"],
        "commodity_id": seeded_env["commodity"]["id"], "railway_siding_id": saved.json()["id"],
        "expected_bags": 100,
    })
    assert op.status_code == 201, op.text


def test_link_legacy_siding_restores_visibility_without_cross_depot_access(client, seeded_env, db_session):
    admin, field = seeded_env["admin_headers"], seeded_env["field_headers"]
    legacy = RailwaySiding(code="LEGACY", name="Previously saved siding", station_name="Station")
    db_session.add(legacy)
    db_session.commit()
    path = f"/api/v1/masters/sidings/{legacy.id}/depot"
    assert legacy.id not in [s["id"] for s in client.get("/api/v1/masters/sidings", headers=field).json()]
    payload = {"depot_id": seeded_env["depot"]["id"]}
    assert client.patch(path, headers=field, json=payload).status_code == 403
    assert client.patch(path, headers=admin, json={"depot_id": 999999}).status_code == 400
    assert client.patch(path, headers=admin, json=payload).status_code == 200
    assert legacy.id in [s["id"] for s in client.get("/api/v1/masters/sidings", headers=field).json()]
    other = client.post("/api/v1/masters/depots", headers=admin, json={"code": "OTHER", "name": "Other depot"}).json()
    assert client.patch(path, headers=admin, json={"depot_id": other["id"]}).status_code == 409
    foreign = client.post("/api/v1/masters/sidings", headers=admin, json={
        "code": "FOREIGN", "name": "Other siding", "station_name": "Other station", "depot_id": other["id"],
    }).json()
    assert foreign["id"] not in [s["id"] for s in client.get("/api/v1/masters/sidings", headers=field).json()]
