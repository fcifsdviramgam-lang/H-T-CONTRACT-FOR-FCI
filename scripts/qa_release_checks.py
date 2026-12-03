"""Local-only migration/restore and dataset checks. Never accepts a remote DB.

Run with the audit venv; DATABASE_URL must name a freshly created, empty
loopback fci_test_ database. Output contains synthetic measurements, no secrets.
"""
import argparse
import hashlib
import json
import inspect as python_inspect
import os
import statistics
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from sqlalchemy import create_engine, inspect, select, MetaData
from sqlalchemy.engine import make_url


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["seed", "digest", "benchmark"])
    parser.add_argument("--source", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    url = make_url(os.environ["DATABASE_URL"])
    if url.host not in ("localhost", "127.0.0.1") or not (url.database or "").startswith("fci_test_"):
        raise RuntimeError("Only disposable loopback fci_test_ databases are permitted")
    sys.path.insert(0, str(Path(args.source).resolve() / "backend"))
    from app.database import SessionLocal, engine
    import app.models as m
    from app.bootstrap import bootstrap_system

    if args.phase == "digest":
        metadata = MetaData()
        metadata.reflect(bind=engine)
        result = {}
        with engine.connect() as connection:
            for name, table in sorted(metadata.tables.items()):
                if name == "alembic_version":
                    continue
                # Only this additive column is excluded when comparing old/new schemas.
                columns = [c for c in table.columns if c.name != "source_handling_transaction_id"]
                rows = [json.dumps(list(row), default=str, sort_keys=True) for row in connection.execute(select(*columns))]
                result[name] = {"rows": len(rows), "sha256": hashlib.sha256("\n".join(sorted(rows)).encode()).hexdigest()}
    elif args.phase == "seed":
        db = SessionLocal()
        if db.query(m.Operation.id).first():
            raise RuntimeError("Refusing to reseed a nonempty dataset")
        bootstrap_system(db)
        admin = db.query(m.User).filter_by(username="admin").one()
        role = db.query(m.Role).filter_by(code="FIELD_USER").one()
        depot = m.Depot(code="QA-ONLY", name="Synthetic QA depot")
        contractor = m.Contractor(code="QA-ONLY", name="Synthetic QA contractor")
        commodity = m.Commodity(code="QA-ONLY", name="Synthetic QA commodity", default_bag_weight_kg=50)
        db.add_all([depot, contractor, commodity]); db.flush()
        contract = m.Contract(contract_number="SYNTHETIC-QA-ONLY", contractor_id=contractor.id, depot_id=depot.id,
            contract_type="HTC", commencement_date=date(2026, 1, 1), expiry_date=date(2027, 12, 31))
        db.add(contract); db.flush()
        activity = db.query(m.HandlingActivityType).filter_by(code="WAGON_UNLOADING").one()
        rate = m.ContractRate(contract_id=contract.id, activity_type_id=activity.id, description="Synthetic software test only",
            schedule_item_number="QA-ONLY", unit_of_measurement="PER_100_BAGS", base_rate=100, effective_rate=100, effective_from=date(2026, 1, 1))
        db.add(rate); db.flush()
        db.bulk_insert_mappings(m.User, [dict(username=f"qa-field-{i}", full_name=f"Synthetic field {i}", password_hash=admin.password_hash,
            role_id=role.id, module_permissions=["receipt", "issue", "dashboard", "labour", "truck"]) for i in range(100)])
        db.bulk_insert_mappings(m.Truck, [dict(registration_number=f"QA{i:04d}", contractor_id=contractor.id, capacity_bags=1000) for i in range(500)])
        db.bulk_insert_mappings(m.LabourGang, [dict(gang_code=f"QA{i:03d}", gang_name=f"Synthetic gang {i}", contractor_id=contractor.id,
            assigned_depot_id=depot.id, total_labour_count=10) for i in range(100)])
        for i in range(100):
            db.add(m.Operation(operation_number=f"SYNTHETIC-QA-{i}", operation_kind="RECEIPT" if i % 2 == 0 else "ISSUE",
                operation_subtype="RAILWAY_RECEIPT" if i % 2 == 0 else "RAILWAY_DISPATCH", operation_date=date.today(),
                depot_id=depot.id, contractor_id=contractor.id, contract_id=contract.id, commodity_id=commodity.id,
                expected_bags=5000, created_by_id=admin.id))
        db.flush()
        ops = db.query(m.Operation).order_by(m.Operation.id).all()
        for op in ops:
            db.add(m.RailwayRake(operation_id=op.id, rake_number=f"QA-{op.id}", total_wagons=10))
        db.flush()
        rakes = db.query(m.RailwayRake).order_by(m.RailwayRake.id).all()
        db.bulk_insert_mappings(m.RailwayWagon, [dict(operation_id=ops[i // 10].id, rake_id=rakes[i // 10].id,
            commodity_id=commodity.id, wagon_number=f"QA-W{i:04d}", expected_bags=500) for i in range(1000)])
        db.flush()
        wagons = db.query(m.RailwayWagon).order_by(m.RailwayWagon.id).all()
        gangs = db.query(m.LabourGang).order_by(m.LabourGang.id).all()
        trucks = db.query(m.Truck).order_by(m.Truck.id).all()
        start = datetime(2026, 12, 3, 8)
        for batch in range(10):
            db.bulk_insert_mappings(m.HandlingTransaction, [dict(transaction_code=f"SYNTHETIC-T{i}", operation_id=ops[i % 100].id,
                operation_kind=ops[i % 100].operation_kind, transaction_date=date.today(), contractor_id=contractor.id,
                depot_id=depot.id, commodity_id=commodity.id, source_location="QA source", destination_location="QA destination",
                wagon_id=wagons[(i % 100) * 10 + (i // 100) % 10].id, truck_id=trucks[i % 500].id, gang_id=gangs[i % 100].id,
                labour_count=10, activity_type_id=activity.id, actual_bags=10, weight_mt="0.5000", approval_status="VERIFIED",
                start_time=start + timedelta(days=i // 1000), end_time=start + timedelta(days=i // 1000, hours=1),
                entered_by_id=admin.id) for i in range(batch * 5000, (batch + 1) * 5000)])
        db.bulk_insert_mappings(m.PhysicalMovement, [dict(operation_id=ops[i % 100].id, movement_kind=ops[i % 100].operation_kind,
            movement_date=date.today(), commodity_id=commodity.id, wagon_id=wagons[(i % 100) * 10 + (i // 100) % 10].id,
            physical_bags=10, physical_weight_mt="0.5000", recorded_by_id=admin.id) for i in range(50000)])
        db.bulk_insert_mappings(m.Workslip, [dict(workslip_number=f"SYNTHETIC-WS-{i}", workslip_date=date.today(),
            contractor_id=contractor.id, contract_id=contract.id, depot_id=depot.id, commodity_id=commodity.id,
            operation_id=ops[i % 100].id, operation_kind=ops[i % 100].operation_kind,
            total_bags=10, total_weight_mt="0.5000", total_amount="10.00", prepared_by_id=admin.id) for i in range(10000)])
        db.flush()
        slips = db.query(m.Workslip).order_by(m.Workslip.id).all()
        db.bulk_insert_mappings(m.WorkslipItem, [dict(workslip_id=w.id, activity_type_id=activity.id, contract_rate_id=rate.id,
            description="Synthetic software test only", unit_of_measurement="PER_100_BAGS", quantity="0.1000",
            bags_count=10, weight_mt="0.5000", applicable_rate="100.0000", calculated_amount="10.00") for w in slips])
        db.commit()
        result = {"field_users": 100, "trucks": 500, "gangs": 100, "wagons": 1000, "handling_entries": 50000,
            "physical_events": 50000, "workslips": 10000, "rates": "synthetic only"}
        db.close()
    else:
        from fastapi.testclient import TestClient
        from sqlalchemy import event
        from app.main import app
        from app.security import create_access_token
        db = SessionLocal()
        token = create_access_token(db.query(m.User).filter_by(username="admin").one())
        db.close()
        queries = [0]
        @event.listens_for(engine, "before_cursor_execute")
        def count_query(*_args):
            queries[0] += 1
        result = {}
        with TestClient(app) as client:
            for route in ["/api/v1/dashboard/summary", "/api/v1/labour/productivity", "/api/v1/operations", "/api/v1/workslips", "/api/v1/trucks"]:
                samples, counts = [], []
                for _ in range(3):
                    queries[0] = 0
                    started = time.perf_counter()
                    response = client.get(route, headers={"Authorization": f"Bearer {token}"})
                    samples.append(round((time.perf_counter() - started) * 1000, 2))
                    counts.append(queries[0])
                    assert response.status_code == 200, route
                body = response.json()
                result[route] = {"milliseconds": samples, "median_ms": statistics.median(samples),
                    "sql_queries": counts, "returned_rows": len(body) if isinstance(body, list) else None}
        # Also compare the same full 10,000 rows, independently of the new HTTP
        # pagination. Calling the Python function here is local QA, not an API.
        from app.routers.workslips import list_workslips
        samples, counts = [], []
        for _ in range(3):
            with SessionLocal() as db:
                admin=db.query(m.User).filter_by(username='admin').one()
                kwargs={'status':None,'admin':admin,'db':db}
                if 'limit' in python_inspect.signature(list_workslips).parameters:
                    kwargs.update(limit=10000,offset=0,search=None)
                queries[0]=0
                started=time.perf_counter()
                rows=list_workslips(**kwargs)
                samples.append(round((time.perf_counter()-started)*1000,2)); counts.append(queries[0])
                assert len(rows)==10000
        result['workslips_full_function']={'milliseconds':samples,'median_ms':statistics.median(samples),'sql_queries':counts,'returned_rows':10000}
        event.remove(engine, "before_cursor_execute", count_query)
    Path(args.output).write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
