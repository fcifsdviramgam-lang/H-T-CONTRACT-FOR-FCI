import os
import asyncio
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from app.config import get_settings
from app.database import Base, engine, SessionLocal, get_db
from app.bootstrap import bootstrap_system
from app.routers import (
    auth,
    users,
    masters,
    contracts,
    operations,
    daily_issue,
    receipt_work,
    labour,
    labour_import,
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
    # Keep database-dependent request stages below the pool's capacity. Otherwise
    # many authentication dependencies can hold every connection while waiting
    # for route workers and dependency cleanup, starving the remaining requests.
    _app.state.request_gate = asyncio.Semaphore(10)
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


class DatabaseRequestGate:
    """Queue excess work asynchronously, retaining a permit through session cleanup."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        async with scope['app'].state.request_gate:
            await self.app(scope, receive, send)


app.add_middleware(DatabaseRequestGate)

origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins if origins else ["*"],
    allow_credentials="*" not in origins,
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
    if request.url.path.startswith('/api/') or request.url.path == '/health':
        response.headers['Cache-Control'] = 'no-store'
    return response


@app.get("/health", tags=["System"])
def health_check(db: Session = Depends(get_db)):
    try:
        db.execute(text('SELECT 1'))
    except Exception:
        return JSONResponse(status_code=503, content={"status": "unavailable"})
    return {"status": "ok", "app": settings.APP_NAME, "version": settings.APP_VERSION}


for r in [
    auth.router,
    users.router,
    masters.router,
    contracts.router,
    operations.router,
    daily_issue.router,
    receipt_work.router,
    labour.router,
    labour_import.router,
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
