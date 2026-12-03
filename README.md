# H&T Contract of FCI — Full-Stack Web Application

A database-driven, mobile-first Progressive Web Application (PWA) designed to digitize day-to-day **Handling and Transport (H&T) Contract** operations across Food Corporation of India (FCI) depots, godowns, and railway goods sheds/sidings.

## Architecture & Stack
- **Backend**: FastAPI (Python 3.11), SQLAlchemy 2.0 ORM, Alembic migrations, Pydantic v2 validation, ReportLab A4 PDF engine, openpyxl Excel engine.
- **Database**: PostgreSQL 16 (37 normalized relational tables in `backend/db/schema.sql`) with `NUMERIC` / `Decimal` financial precision and optimistic concurrency locking (`version` columns).
- **Frontend**: React 18, TypeScript, Tailwind CSS, Lucide Icons, PWA (`manifest.json` + `sw.js`), English & Hindi (`हिन्दी`) bilingual UI, offline draft queue with idempotency keys.
- **Deployment**: Multi-stage `Dockerfile`, `docker-compose.yml`, and one-click `render.yaml` Blueprint with `/health` check.

## Key Modules
- **Administrator (12 Modules)**: Dashboard (20 KPIs + Drill-downs + Read-Only AI Ops Assistant), Receipt Operation, Issue Operation, Labour Management, Truck Management, Workslip Management, Bill Management, Contract & Rate Settings, User Management, Reports & MIS, Audit Trail, Settings & Master Data.
- **Field User (5 Modules)**: Dashboard, Receipt Operation, Issue Operation, Labour Management, Truck Management (location-scoped, mobile-first).

## Quick Start (Docker Compose)
```bash
cp .env.example .env
# Edit .env to set strong POSTGRES_PASSWORD, SECRET_KEY, and DEFAULT_ADMIN_PASSWORD
docker compose up --build
```
Access the application at `http://localhost:8000` (API docs at `http://localhost:8000/docs`, health check at `http://localhost:8000/health`).

## Documentation
- [Administrator Setup Guide](docs/ADMIN_SETUP_GUIDE.md)
- [Field User Manual](docs/FIELD_USER_MANUAL.md)
- [Testing Report](docs/TESTING_REPORT.md)
- [Security Report](docs/SECURITY_REPORT.md)
- [Known Limitations & Deployment Status](docs/KNOWN_LIMITATIONS_AND_DEPLOYMENT.md)
