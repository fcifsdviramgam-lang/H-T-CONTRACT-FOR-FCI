from datetime import date
from decimal import Decimal

from app.models import HandlingTransaction, HandlingTransactionRevision, Operation, PhysicalMovement, RailwayWagon
from tests.test_receipt_dispatch_sheet import payload


def stock_setup(client, env):
    op = client.post("/api/v1/operations", headers=env["admin_headers"], json=payload(env, expected_bags=200)).json()
    wagon = client.post("/api/v1/operations/wagons", headers=env["field_headers"], json={"operation_id": op["id"],
        "wagon_number": "STOCK-CORRECTION-W01", "commodity_id": env["commodity"]["id"], "expected_bags": 200}).json()
    data = {"operation_id": op["id"], "transaction_date": date.today().isoformat(), "source_location": "Wagon",
        "destination_location": "Depot", "activity_type_id": env["activities"]["WAGON_UNLOADING"],
        "wagon_id": wagon["id"], "actual_bags": 100, "planned_bags": 100, "weight_mt": "5.0000",
        "record_physical_movement": True, "idempotency_key": "stock-correction-first"}
    result = client.post("/api/v1/operations/transactions", headers=env["field_headers"], json=data)
    assert result.status_code == 201, result.text
    return op, wagon, result.json(), data


def test_physical_edits_and_authorized_zero_correction_keep_stock_and_wagon_consistent(client, seeded_env, db_session):
    op, wagon, tx, data = stock_setup(client, seeded_env)
    entry = db_session.query(PhysicalMovement).one()
    assert entry.handling_transaction_id == tx["id"]
    path = f'/api/v1/operations/transactions/{tx["id"]}'
    edited = client.patch(path, headers=seeded_env["field_headers"], json={"actual_bags": 80})
    assert edited.status_code == 200, edited.text
    assert db_session.get(PhysicalMovement, entry.id).physical_bags == 80
    assert db_session.get(Operation, op["id"]).actual_physical_bags == 80
    assert db_session.get(RailwayWagon, wagon["id"]).actual_bags == 80
    assert client.post(path + "/verify", headers=seeded_env["admin_headers"], json={"action": "APPROVED"}).status_code == 200
    assert client.patch(path, headers=seeded_env["field_headers"], json={"actual_bags": 70}).status_code == 403
    corrected = client.post(path + "/authorize-correction", headers=seeded_env["admin_headers"],
        json={"actual_bags": 0, "reason": "Recount confirmed this was an incorrect stock posting"})
    assert corrected.status_code == 200, corrected.text
    assert db_session.get(PhysicalMovement, entry.id).physical_bags == 0
    assert db_session.get(PhysicalMovement, entry.id).physical_weight_mt == Decimal("0")
    assert db_session.get(Operation, op["id"]).actual_physical_bags == 0
    assert db_session.get(RailwayWagon, wagon["id"]).actual_bags == 0
    revision = db_session.query(HandlingTransactionRevision).one()
    assert revision.previous_snapshot["physical_entry"]["physical_bags"] == 80
    assert revision.updated_snapshot["physical_entry"]["physical_bags"] == 0


def test_internal_handling_corrections_leave_physical_stock_unchanged(client, seeded_env, db_session):
    op, wagon, tx, data = stock_setup(client, seeded_env)
    internal = client.post("/api/v1/operations/transactions", headers=seeded_env["field_headers"],
        json={**data, "activity_type_id": seeded_env["activities"]["PILLING"], "record_physical_movement": False,
              "idempotency_key": "stock-correction-internal"}).json()
    assert client.post(f'/api/v1/operations/transactions/{internal["id"]}/authorize-correction', headers=seeded_env["admin_headers"],
        json={"actual_bags": 90, "reason": "Cannot attach internal work to stock", "physical_entry_id": db_session.query(PhysicalMovement).one().id}).status_code == 400
    corrected = client.post(f'/api/v1/operations/transactions/{internal["id"]}/authorize-correction', headers=seeded_env["admin_headers"],
        json={"actual_bags": 90, "reason": "Corrected internal handling tally"})
    assert corrected.status_code == 200
    assert db_session.query(PhysicalMovement).one().physical_bags == 100
    assert db_session.get(Operation, op["id"]).actual_physical_bags == 100


def test_old_stock_record_is_linked_only_when_both_sides_match_uniquely(client, seeded_env, db_session):
    op, wagon, tx, data = stock_setup(client, seeded_env)
    entry = db_session.query(PhysicalMovement).one()
    entry.handling_transaction_id = None; db_session.commit(); db_session.expire_all()
    response = client.post(f'/api/v1/operations/transactions/{tx["id"]}/authorize-correction', headers=seeded_env["admin_headers"],
        json={"actual_bags": 95, "reason": "Reconciled unique original tally"})
    assert response.status_code == 200, response.text
    assert db_session.get(PhysicalMovement, entry.id).handling_transaction_id == tx["id"]
    assert db_session.get(PhysicalMovement, entry.id).physical_bags == 95


def test_ambiguous_old_stock_requires_explicit_admin_selection(client, seeded_env, db_session):
    op, wagon, first, data = stock_setup(client, seeded_env)
    second = client.post("/api/v1/operations/transactions", headers=seeded_env["field_headers"],
        json={**data, "idempotency_key": "stock-correction-second"}).json()
    entries = db_session.query(PhysicalMovement).order_by(PhysicalMovement.id).all()
    original_id = entries[0].id
    for entry in entries:
        entry.handling_transaction_id = None
    db_session.commit(); db_session.expire_all()
    path = f'/api/v1/operations/transactions/{first["id"]}'
    body = {"actual_bags": 90, "reason": "Matched original load against the stock register"}
    assert client.post(path + "/authorize-correction", headers=seeded_env["admin_headers"], json=body).status_code == 409
    assert db_session.get(HandlingTransaction, first["id"]).actual_bags == 100
    assert client.get(path + "/stock-entries", headers=seeded_env["field_headers"]).status_code == 403
    options = client.get(path + "/stock-entries", headers=seeded_env["admin_headers"]).json()
    assert len(options["entries"]) == 2
    response = client.post(path + "/authorize-correction", headers=seeded_env["admin_headers"], json={**body, "physical_entry_id": original_id})
    assert response.status_code == 200, response.text
    assert db_session.get(PhysicalMovement, original_id).physical_bags == 90
    assert db_session.get(Operation, op["id"]).actual_physical_bags == 190
    assert db_session.get(HandlingTransaction, second["id"]).actual_bags == 100
    assert client.post(f'/api/v1/operations/transactions/{second["id"]}/authorize-correction', headers=seeded_env["admin_headers"],
        json={**body, "physical_entry_id": original_id}).status_code == 409


def test_stock_entry_selection_cannot_cross_movements(client, seeded_env, db_session):
    op, wagon, tx, data = stock_setup(client, seeded_env)
    entry = db_session.query(PhysicalMovement).one()
    entry.handling_transaction_id = None; db_session.commit(); db_session.expire_all()
    other = client.post("/api/v1/operations", headers=seeded_env["admin_headers"],
        json={**payload(seeded_env), "idempotency_key": "stock-other-movement"}).json()
    other_tx = client.post("/api/v1/operations/transactions", headers=seeded_env["field_headers"], json={**data,
        "operation_id": other["id"], "wagon_id": None, "idempotency_key": "stock-other-transaction"}).json()
    other_entry = db_session.query(PhysicalMovement).filter_by(handling_transaction_id=other_tx["id"]).one()
    response = client.post(f'/api/v1/operations/transactions/{tx["id"]}/authorize-correction', headers=seeded_env["admin_headers"],
        json={"actual_bags": 90, "physical_entry_id": other_entry.id, "reason": "Attempt to use a different movement"})
    assert response.status_code == 400
    assert db_session.get(PhysicalMovement, entry.id).physical_bags == 100
    assert db_session.get(PhysicalMovement, other_entry.id).physical_bags == 100
