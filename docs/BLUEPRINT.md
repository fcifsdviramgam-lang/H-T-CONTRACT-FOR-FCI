# H&T Contract of FCI — Repository Blueprint

## 1. System Overview

**H&T Contract of FCI** is a database-driven Progressive Web Application (PWA) for digitizing Handling and Transport contract operations across Food Corporation of India depots.

- **Primary users:** Depot administrators and field users
- **Core domains:** receipts, issues, labour, trucks, workslips, contracts, billing, reports, master data, and audit
- **Deployment shape:** React PWA + FastAPI API + PostgreSQL, packaged by Docker
- **Source repository:** [fcifsdviramgam-lang/H-T-CONTRACT-FOR-FCI](https://github.com/fcifsdviramgam-lang/H-T-CONTRACT-FOR-FCI)

## 2. Architecture

```mermaid
flowchart LR
    A[React 18 PWA] -->|HTTPS / JSON| B[FastAPI]
    A -->|Offline draft queue| C[Browser Storage]
    C -->|Replay with idempotency key| B
    B -->|SQLAlchemy 2.0| D[(PostgreSQL 16)]
    B --> E[Security & Audit]
    B --> F[Billing & Reconciliation]
    B --> G[PDF / Excel Exports]
    B --> H[Read-Only AI Assistant]
```

### Runtime containers

| Container | Technology | Responsibility |
|---|---|---|
| `app` | Python 3.11, FastAPI, Uvicorn | API, authentication, business logic, reports, static frontend delivery |
| `db` | PostgreSQL 16 Alpine | Persistent relational data |
| Browser | React, TypeScript, Tailwind | Interactive PWA and offline queue |

Docker Compose exposes the application on port `8000` and PostgreSQL on port `5432`; production deployment is also described in `render.yaml`.

## 3. Repository Layout

```text
H-T-CONTRACT-FOR-FCI/
├── backend/
│   ├── app/
│   │   ├── main.py              # Application startup, middleware, static app
│   │   ├── config.py            # Environment configuration
│   │   ├── database.py          # SQLAlchemy engine and session setup
│   │   ├── bootstrap.py         # Initial database and administrator setup
│   │   ├── models.py            # ORM domain entities
│   │   ├── schemas.py           # Pydantic request/response models
│   │   ├── security.py          # Authentication and authorization
│   │   ├── routers/             # FastAPI route modules
│   │   └── services/            # Audit, billing, exports, reconciliation, AI
│   ├── db/schema.sql            # 37-table normalized PostgreSQL schema
│   ├── alembic/                 # Database migrations
│   ├── tests/                   # Backend test suite
│   ├── alembic.ini
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.tsx              # Route and application shell selection
│   │   ├── main.tsx             # React entry point
│   │   ├── components/          # Shared layout and navigation
│   │   ├── pages/               # Login, dashboard, operations, billing, governance
│   │   ├── services/            # API client and offline queue
│   │   ├── i18n/                # English and Hindi resources
│   │   ├── types/               # Shared TypeScript types
│   │   └── __tests__/           # Frontend tests
│   ├── public/                  # PWA assets and service worker files
│   ├── package.json
│   └── vite.config.ts
├── docs/
│   ├── ADMIN_SETUP_GUIDE.md
│   ├── FIELD_USER_MANUAL.md
│   ├── SECURITY_REPORT.md
│   ├── TESTING_REPORT.md
│   └── KNOWN_LIMITATIONS_AND_DEPLOYMENT.md
├── Dockerfile
├── docker-compose.yml
└── render.yaml
```

## 4. Technology Blueprint

| Area | Technologies |
|---|---|
| Backend | Python 3.11, FastAPI, Uvicorn, SQLAlchemy 2, Alembic, Pydantic 2 |
| Database | PostgreSQL 16, NUMERIC/Decimal precision, optimistic locking with versions |
| Frontend | React 18, TypeScript 5, Vite 5, Tailwind CSS 3, Lucide React |
| PWA | Web manifest, service worker, browser draft queue |
| Reports | ReportLab for A4 PDFs, openpyxl for Excel |
| Authentication | PyJWT and bcrypt |
| Testing | Pytest and Vitest |
| Operations | Docker, Docker Compose, Render Blueprint |

The repository language mix is primarily Python (64.5%) and TypeScript (26.5%), with PostgreSQL DDL, JavaScript, Docker, CSS, and HTML as supporting languages.

## 5. Backend API Domain Map

| Router/domain | Responsibility |
|---|---|
| `auth` | Login, JWT issuance, current-user identity |
| `users` | User administration and role assignment |
| `masters` | Locations, commodities, contractors, and configuration master data |
| `dashboard` | KPI summaries and drill-down information |
| `operations` | Receipt and issue transactions |
| `labour` | Labour records and attendance-oriented operations |
| `trucks` | Truck, trip, and transport operations |
| `workslips` | Workslip creation and workflow |
| `contracts` | Contract and rate configuration |
| `bills` | Billing preparation, validation, and status |
| `reports` | Operational and export reports |
| `audit` | Audit trail retrieval |
| `ai` | Read-only operational assistant endpoints |

Core services separate reusable policy and processing concerns:

- **Audit:** records actor, timestamp, entity, action, and change context
- **Billing:** calculates contract and workslip billing values
- **Reconciliation:** compares operational quantities and billing data
- **Exports:** generates PDF and Excel outputs
- **AI assistant:** provides read-only operational analysis rather than mutating answers

## 6. Frontend Domain Map

### Shared shell

- `App.tsx` controls application routing and role-aware page selection.
- `Layout.tsx` provides navigation, role context, language, and responsive PWA shell behavior.
- `api.ts` centralizes HTTP requests and authentication headers.
- `offlineQueue.ts` stores drafts locally and retries submissions when connectivity returns.

### Pages

| Page | Main responsibility |
|---|---|
| `LoginPage` | Authentication and language-aware sign-in |
| `DashboardPage` | KPI cards and operational summaries |
| `OperationsPage` | Receipt and issue workflows |
| `LabourTruckPage` | Labour and truck operations |
| `AdminBillingPage` | Billing review, generation, and exports |
| `AdminGovernancePage` | Governance and administration workflows |

### Role model

- **Administrator:** full operational and configuration modules.
- **Field user:** location-scoped receipt, issue, labour, truck, and dashboard workflows.
- Frontend navigation and backend authorization should both enforce role boundaries.

## 7. Data Blueprint

The backend ORM and `backend/db/schema.sql` model approximately 37 normalized tables. Major aggregates are:

- Depot and location hierarchy
- Contract and contractor master data
- Commodities and capacity units
- Receipts and issues
- Labour and labour deployment
- Trucks and transport movements
- Workslips
- Bills and billing rates
- Users and roles
- Audit records
- Idempotency and offline submission markers

Financial values use `NUMERIC`/`Decimal` types. Mutating entities use version fields to support optimistic concurrency where implemented.

## 8. End-to-End Data Flow

1. A user signs in through the frontend.
2. The frontend receives a JWT and stores session state.
3. Page services call versioned FastAPI endpoints with authentication context.
4. Routers validate Pydantic inputs and enforce role/location authorization.
5. SQLAlchemy models query or mutate PostgreSQL tables.
6. Services perform reconciliation, billing, export, or audit processing.
7. API responses update React state and render translated UI.
8. If offline, the frontend queues drafts and retries them when connectivity returns.

## 9. Security Blueprint

Required production controls include:

- Replace default database, JWT, and administrator credentials.
- Use HTTPS and secure secret management.
- Apply least-privilege role and depot-location checks on every protected endpoint.
- Validate all incoming data using Pydantic schemas.
- Use parameterized ORM queries and avoid raw SQL except controlled migrations/reports.
- Keep detailed audit trails for financial and operational mutations.
- Prevent sensitive values and password hashes from being returned by APIs.
- Restrict CORS and administrative routes appropriately.
- Rotate secrets and review dependencies periodically.

## 10. PWA Blueprint

- `manifest.json` defines installable application metadata.
- `sw.js` provides asset and application caching behavior.
- Offline drafts use browser storage and idempotency keys.
- Queued requests should be deduplicated and replayed safely.
- UI should clearly indicate queued, syncing, and confirmed states.

## 11. Deployment Blueprint

### Local development

```bash
cp .env.example .env
# Set POSTGRES_PASSWORD, SECRET_KEY, and DEFAULT_ADMIN_PASSWORD
cd backend
pip install -r requirements.txt
cd ../frontend
npm install
npm run dev
```

The Docker Compose workflow is:

```bash
docker compose up --build
```

After startup:

- Application: `http://localhost:8000`
- API documentation: `http://localhost:8000/docs`
- Health endpoint: `http://localhost:8000/health`

### Container build

The Dockerfile uses a multi-stage build to produce frontend assets and run the FastAPI application with Uvicorn. PostgreSQL data is retained through the `pgdata` named volume.

## 12. Recommended Development Conventions

- Keep routers thin; place calculations and cross-model workflows in services.
- Keep schemas explicit for create, update, and response payloads.
- Add migrations for every schema change.
- Keep financial calculations Decimal-safe and test rounding boundaries.
- Use idempotency keys for offline replay and repeated mutations.
- Enforce both role and location scope in backend dependencies.
- Add API tests for authorization, concurrency, and audit behavior.
- Add frontend tests for role routing, forms, offline queue replay, and exports.
- Keep English and Hindi translation keys synchronized.

## 13. Blueprint Validation Checklist

- [ ] Confirm and document all 37 database entities and relationships.
- [ ] Validate every API route against role and depot/location authorization.
- [ ] Document JWT expiry, refresh, and logout behavior.
- [ ] Test Docker startup from a clean environment.
- [ ] Test database migrations from the oldest supported revision.
- [ ] Test offline queue replay across repeated submissions.
- [ ] Verify PDF and Excel exports against real billing calculations.
- [ ] Add CI workflows for backend and frontend tests.
- [ ] Replace development secrets before production deployment.
- [ ] Add health, readiness, backup, restore, and monitoring procedures.
