import os
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError, DataError
from sqlalchemy.orm.exc import StaleDataError
from app.config import get_settings
from app.database import Base, engine, SessionLocal
from app.bootstrap import bootstrap_system
from app.routers import (
    auth,
    users,
    masters,
    contracts,
    operations,
    labour,
    trucks,
    workslips,
    bills,
    dashboard,
    reports,
    audit,
    ai,
)

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        bootstrap_system(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Handling & Transport (H&T) Contract Management System for Food Corporation of India",
    lifespan=lifespan,
)


@app.exception_handler(IntegrityError)
async def integrity_conflict(_request: Request, _exc: IntegrityError):
    return JSONResponse(status_code=409, content={"detail": "Record conflicts with existing data or an invalid reference. Refresh and retry."})


@app.exception_handler(StaleDataError)
async def stale_update(_request: Request, _exc: StaleDataError):
    return JSONResponse(status_code=409, content={"detail": "Concurrent update conflict. Refresh before retrying."})


@app.exception_handler(DataError)
async def unsupported_value(_request: Request, _exc: DataError):
    return JSONResponse(status_code=422, content={"detail": "A value exceeds the supported database range or format. Correct the entry and retry."})

origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    return response


@app.get("/health", tags=["System"])
def health_check():
    return {"status": "ok", "app": settings.APP_NAME, "version": settings.APP_VERSION}


for r in [
    auth.router,
    users.router,
    masters.router,
    contracts.router,
    operations.router,
    labour.router,
    trucks.router,
    workslips.router,
    bills.router,
    dashboard.router,
    reports.router,
    audit.router,
    ai.router,
]:
    app.include_router(r)

# Serve built React PWA frontend when present (single-service Render/Docker deployment)
FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists() and (FRONTEND_DIST / "index.html").exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "API endpoint not found"})
        candidate = (FRONTEND_DIST / full_path).resolve()
        if not candidate.is_relative_to(FRONTEND_DIST.resolve()):
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        if full_path and candidate.exists() and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
