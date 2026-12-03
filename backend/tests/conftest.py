import os
import tempfile
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

# Configure isolated test environment BEFORE importing app modules
_tmp_db = tempfile.NamedTemporaryFile(prefix="fci_test_", suffix=".db", delete=False)
_tmp_db.close()
_test_url = os.getenv("FCI_TEST_DATABASE_URL", f"sqlite:///{_tmp_db.name}")
if os.getenv("FCI_TEST_DATABASE_URL", "").startswith("sqlite"):
    raise RuntimeError("Use the automatically created disposable SQLite test database")
if not _test_url.startswith("sqlite"):
    _url = make_url(_test_url)
    if _url.host not in ("localhost", "127.0.0.1") or not (_url.database or "").startswith("fci_test_"):
        raise RuntimeError("Destructive tests require a loopback fci_test_ database")
os.environ["DATABASE_URL"] = _test_url
os.environ["SECRET_KEY"] = "test-only-secret-key-not-for-production-use-1234567890"
os.environ["DEFAULT_ADMIN_USERNAME"] = "admin"
os.environ["DEFAULT_ADMIN_PASSWORD"] = "AdminPass@123"
os.environ["LOGIN_RATE_LIMIT_MAX_ATTEMPTS"] = "5"

from app.database import Base, get_db  # noqa: E402
from app.bootstrap import bootstrap_system  # noqa: E402
from app.main import app  # noqa: E402
from app.security import _login_attempts  # noqa: E402


@pytest.fixture(scope="function")
def db_session():
    _login_attempts.clear()
    engine = create_engine(_test_url, connect_args={"check_same_thread": False} if _test_url.startswith("sqlite") else {}, future=True)
    if _test_url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _foreign_keys(connection, _record):
            connection.execute("PRAGMA foreign_keys=ON")
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    db = TestingSession()
    bootstrap_system(db)
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


@pytest.fixture(scope="function")
def client(db_session):
    def _override_get_db():
        try:
            yield db_session
        except Exception:
            db_session.rollback()
            raise
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def login_token(client: TestClient, username: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="function")
def seeded_env(client: TestClient):
    """Creates isolated test-environment master data, contract, admin & field user tokens."""
    admin_tok = login_token(client, "admin", "AdminPass@123")
    ah = auth_headers(admin_tok)

    depot = client.post("/api/v1/masters/depots", headers=ah, json={"code": "DEP01", "name": "Test FSD Depot", "district": "Mehsana", "state": "Gujarat"}).json()
    siding = client.post("/api/v1/masters/sidings", headers=ah, json={"code": "SID01", "name": "Test Railway Siding", "station_name": "Mehsana Jn", "depot_id": depot["id"]}).json()
    godown = client.post("/api/v1/masters/godowns", headers=ah, json={"depot_id": depot["id"], "godown_number": "G-01", "capacity_mt": "5000"}).json()
    commodity = client.post("/api/v1/masters/commodities", headers=ah, json={"code": "WHEAT", "name": "Wheat", "default_bag_weight_kg": "50.000"}).json()
    contractor = client.post("/api/v1/masters/contractors", headers=ah, json={"code": "CTR01", "name": "Test H&T Contractor"}).json()

    contract = client.post(
        "/api/v1/contracts",
        headers=ah,
        json={
            "contract_number": "FCI/TEST/HTC/2026-01",
            "contractor_id": contractor["id"],
            "contract_type": "HTC",
            "depot_id": depot["id"],
            "railway_siding_id": siding["id"],
            "commencement_date": "2026-01-01",
            "expiry_date": "2027-12-31",
            "default_gst_percent": "0.000",
            "default_tds_percent": "0.000",
            "rounding_rule": "NEAREST_PAISA",
        },
    ).json()

    activities = {a["code"]: a["id"] for a in client.get("/api/v1/masters/activity-types", headers=ah).json()}

    # Configure illustrative test rate ONLY for software testing (INR 250 per 100 bags)
    for code in ["DIRECT_WAGON_TO_TRUCK", "WAGON_UNLOADING", "PILLING", "DE_PILLING", "PLATFORM_TO_TRUCK", "STACKING_GODOWN", "DIRECT_TRUCK_TO_WAGON"]:
        client.post(
            "/api/v1/contracts/rates",
            headers=ah,
            json={
                "contract_id": contract["id"],
                "activity_type_id": activities[code],
                "schedule_item_number": f"SCH-{code[:6]}",
                "description": f"Test rate for {code}",
                "unit_of_measurement": "PER_100_BAGS",
                "rate_mode": "FIXED",
                "base_rate": "250.0000",
                "effective_from": "2026-01-01",
                "is_billable": True,
                "allow_with_composite": False,
            },
        )

    # Create a Field User scoped to depot DEP01
    field_user = client.post(
        "/api/v1/users",
        headers=ah,
        json={
            "username": "field1",
            "full_name": "Field Operator One",
            "temporary_password": "FieldPass@123",
            "role_code": "FIELD_USER",
            "module_permissions": ["dashboard", "receipt", "issue", "labour", "truck"],
            "locations": [{"depot_id": depot["id"], "railway_siding_id": siding["id"]}],
        },
    ).json()
    field_tok = login_token(client, "field1", "FieldPass@123")
    fh = auth_headers(field_tok)
    changed = client.post("/api/v1/auth/change-password", headers=fh, json={"current_password": "FieldPass@123", "new_password": "FieldReady@123"})
    assert changed.status_code == 200, changed.text
    fh = auth_headers(changed.json()["access_token"])

    return {
        "admin_headers": ah,
        "field_headers": fh,
        "depot": depot,
        "siding": siding,
        "godown": godown,
        "commodity": commodity,
        "contractor": contractor,
        "contract": contract,
        "activities": activities,
        "field_user": field_user,
    }
