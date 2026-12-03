# Security & Audit Trail Report — H&T Contract of FCI

## 1. Authentication & Session Security
- **Password Hashing**: `bcrypt` with 12 salt rounds (`app/security.py`). Passwords are never stored or logged in plaintext.
- **Session Tokens**: Signed HS256 JWTs with configurable expiration (`ACCESS_TOKEN_EXPIRE_MINUTES`, default 480 minutes) and secret sourced strictly from environment variable `SECRET_KEY`.
- **Login Rate Limiting**: Sliding-window brute-force protection keyed by `(client_ip, username)` returning HTTP `429 Too Many Requests` after 5 failed attempts within 300 seconds.

## 2. Authorization & Data Isolation
- **Role-Based Access Control (RBAC)**: Strict server-side `require_admin` dependency blocks Field Users from User Management, Contract Rates, Workslips, Contractor Bills, Audit Trail, MIS Exports, and AI Ops endpoints.
- **Location-Based Scoping**: Field Users assigned to specific Depots/Sidings are restricted via `enforce_depot_access()` and `get_allowed_depot_ids()` across reads and writes.
- **Record Locking & Revision Control**: Verified/Approved operations, handling transactions, and workslips are locked (`is_locked = True`). Corrections require Admin-only `/authorize-correction` with a mandatory written reason and immutable before/after snapshot in `handling_transaction_revisions`.

## 3. Injection, XSS, Financial & Concurrency Protections
- **SQL Injection**: All queries use SQLAlchemy 2.0 parameterized ORM statements; zero string-interpolated SQL.
- **XSS & Browser Hardening**: React auto-escapes rendered values, and FastAPI middleware enforces `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and `X-XSS-Protection: 1; mode=block`.
- **Input Validation**: Strict Pydantic v2 schemas enforce non-negative integer bag counts (`ge=0`), non-negative Decimal weights/rates, and normalized vehicle/wagon identifiers.
- **Decimal Financial Precision**: All monetary amounts, tax rates, and weights use PostgreSQL `NUMERIC` + Python `Decimal` (zero floating-point money).
- **Concurrency & Idempotency**: Optimistic version locking (`expected_version`) prevents lost updates on wagons; unique `idempotency_key` columns prevent duplicate submissions from double-clicks or offline sync retries.

## 4. Immutable Audit Trail
- All critical events (`USER_LOGIN`, `LOGIN_FAILED`, `USER_CREATED`, `CONTRACT_RATE_REVISED`, `OPERATION_CREATED`, `HANDLING_TRANSACTION_CREATED`, `AUTHORIZED_CORRECTION`, `WORKSLIP_GENERATED`, `BILL_GENERATED`, `PAYMENT_RECORDED`) are appended to `audit_logs` with user, timestamp, IP address, previous JSON, updated JSON, and reason.
- No DELETE or UPDATE endpoints exist for `audit_logs`, and Field Users receive HTTP `403` on read attempts.
