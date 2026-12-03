from sqlalchemy import create_engine, event, text
from fastapi import Depends, Request
from sqlalchemy.orm import sessionmaker, declarative_base
from app.config import get_settings

settings = get_settings()

connect_args = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
    future=True,
)

if settings.DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def protect_writes(request: Request, db=Depends(get_db)):
    """Serialize operational writes across instances without blocking read-only traffic.

    The transaction-scoped lock protects count-based document numbering and
    multi-record eligibility checks. PostgreSQL releases it on commit/rollback.
    SQLite remains a development/test backend; production uses PostgreSQL.
    """
    if request.method not in ("GET", "HEAD", "OPTIONS") and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(1263098196)"))
