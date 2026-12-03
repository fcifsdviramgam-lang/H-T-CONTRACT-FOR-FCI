"""Synthetic, isolated regressions discovered during the complete application audit."""
from datetime import date
from decimal import Decimal

import pytest

from app.models import User, HandlingTransaction, PhysicalMovement, Workslip
from app.main import app
from .test_mandatory_cases import _create_op


def ready_field(db, env):
    user = db.get(User, env["field_user"]["id"])
    user.must_change_password = False
    db.commit()
    return user


def transaction(client, env, op, **overrides):
    payload = {
        "operation_id": op["id"], "transaction_date": date.today().isoformat(),
        "source_location": "Test wagon", "destination_location": "Test platform",
        "activity_type_id": env["activities"]["WAGON_UNLOADING"],
        "actual_bags": 1000, "record_physical_movement": True,
    }
    payload.update(overrides)
    response = client.post("/api/v1/operations/transactions", headers=env["field_headers"], json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_empty_location_scope_denies_access(client, seeded_env, db_session):
    env = seeded_env
    user = ready_field(db_session, env)
    op = _create_op(client, env["admin_headers"], env)
    user.locations.clear()
    db_session.commit()
    assert client.get("/api/v1/masters/depots", headers=env["field_headers"]).json() == []
    assert client.get("/api/v1/operations", headers=env["field_headers"]).json() == []
    assert client.get(f"/api/v1/operations/{op['id']}", headers=env["field_headers"]).status_code == 403


def test_permissions_revoked_immediately_on_existing_session(client, seeded_env, db_session):
    env = seeded_env
    user = ready_field(db_session, env)
    user.module_permissions = []
    db_session.commit()
    for path in ["/api/v1/labour/gangs", "/api/v1/trucks", "/api/v1/dashboard/summary"]:
        assert client.get(path, headers=env["field_headers"]).status_code == 403, path


def test_temporary_password_cannot_bypass_frontend_prompt(client, seeded_env, db_session):
    env = seeded_env
    db_session.get(User, env["field_user"]["id"]).must_change_password = True
    db_session.commit()
    assert client.get("/api/v1/auth/me", headers=env["field_headers"]).status_code == 200
    assert client.get("/api/v1/operations", headers=env["field_headers"]).status_code == 403


def test_password_reset_revokes_old_tokens(client, seeded_env, db_session):
    env = seeded_env
    ready_field(db_session, env)
    response = client.post(f"/api/v1/users/{env['field_user']['id']}/reset-password",
        headers=env["admin_headers"], json={"new_temporary_password": "ResetForAudit!123"})
    assert response.status_code == 200
    assert client.get("/api/v1/auth/me", headers=env["field_headers"]).status_code == 401


def test_unknown_operation_workflow_cannot_be_saved(client, seeded_env, db_session):
    env = seeded_env
    ready_field(db_session, env)
    op = _create_op(client, env["field_headers"], env)
    response = client.post(f"/api/v1/operations/{op['id']}/workflow",
        headers=env["field_headers"], json={"action": "PAID_WITHOUT_APPROVAL"})
    assert response.status_code == 400
    assert client.get(f"/api/v1/operations/{op['id']}", headers=env["field_headers"]).json()["status"] == op["status"]


def test_wagon_cannot_be_linked_across_operations(client, seeded_env, db_session):
    env = seeded_env
    ready_field(db_session, env)
    op1 = _create_op(client, env["field_headers"], env)
    op2 = _create_op(client, env["field_headers"], env, rake="TEST-OTHER")
    wagon = client.post("/api/v1/operations/wagons", headers=env["field_headers"], json={
        "operation_id": op2["id"], "wagon_number": "TEST-XREF", "commodity_id": env["commodity"]["id"], "expected_bags": 1000,
    }).json()
    response = client.post("/api/v1/operations/transactions", headers=env["field_headers"], json={
        "operation_id": op1["id"], "transaction_date": date.today().isoformat(),
        "source_location": "A", "destination_location": "B", "wagon_id": wagon["id"],
        "activity_type_id": env["activities"]["WAGON_UNLOADING"], "actual_bags": 10,
    })
    assert response.status_code == 400


def test_quantity_edit_updates_physical_totals_atomically(client, seeded_env, db_session):
    env = seeded_env
    ready_field(db_session, env)
    op = _create_op(client, env["field_headers"], env)
    txn = transaction(client, env, op)
    response = client.patch(f"/api/v1/operations/transactions/{txn['id']}", headers=env["field_headers"],
        json={"actual_bags": 900, "expected_version": 1})
    assert response.status_code == 200, response.text
    reconciliation = client.get(f"/api/v1/operations/{op['id']}", headers=env["field_headers"]).json()["reconciliation"]
    assert reconciliation["physical_bags"] == 900
    assert reconciliation["total_handling_activity_volume_bags"] == 900
    assert Decimal(reconciliation["physical_weight_mt"]) == Decimal("45")


def test_cancelled_transaction_excluded_from_physical_totals(client, seeded_env, db_session):
    env = seeded_env
    ready_field(db_session, env)
    op = _create_op(client, env["field_headers"], env)
    txn = transaction(client, env, op)
    response = client.post(f"/api/v1/operations/transactions/{txn['id']}/verify",
        headers=env["admin_headers"], json={"action": "CANCELLED", "remarks": "Synthetic cancellation test"})
    assert response.status_code == 200
    reconciliation = client.get(f"/api/v1/operations/{op['id']}", headers=env["field_headers"]).json()["reconciliation"]
    assert reconciliation["physical_bags"] == 0
    assert reconciliation["total_handling_activity_volume_bags"] == 0


def test_stale_transaction_edit_is_rejected(client, seeded_env, db_session):
    env = seeded_env
    ready_field(db_session, env)
    op = _create_op(client, env["field_headers"], env)
    txn = transaction(client, env, op)
    response = client.patch(f"/api/v1/operations/transactions/{txn['id']}", headers=env["field_headers"],
        json={"actual_bags": 900, "expected_version": 99})
    assert response.status_code == 409
    assert db_session.get(HandlingTransaction, txn["id"]).actual_bags == 1000


def test_all_declared_api_endpoints_require_authentication(client):
    checked = 0
    for path, methods in app.openapi()["paths"].items():
        if not path.startswith("/api/") or path == "/api/v1/auth/login":
            continue
        import re
        url = re.sub(r"\{[^}]+\}", "1", path)
        for method in methods:
            if method not in {"get", "post", "patch", "put", "delete"}:
                continue
            response = client.request(method, url, json={} if method != "get" else None)
            assert response.status_code == 401, (method, path, response.status_code)
            checked += 1
    assert checked > 60
