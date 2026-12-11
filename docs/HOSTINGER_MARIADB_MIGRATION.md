# H&T Contract: Render PostgreSQL to Hostinger MariaDB

## Verified discovery, 12 December 2026 (India)

- Source application: `h-and-t-contract-fci-un0p` in the previously authorized
  FCI FSD VIRAMGAM workspace; repository `fcifsdviramgam-lang/H-T-CONTRACT-FOR-FCI`.
- Source database: `fci-ht-postgres-un0p`, PostgreSQL 16, database `fci_ht_db`.
- The database was reported available, but its empty external IP allowlist
  prevented the connected read-only query service from connecting.
- Hostinger's connected account tools were unavailable in this session.
  Dashboard sign-in did not succeed. The site's cloud-browser access limitation
  prevents completing the import through that route.
- The owner confirmed Web/Cloud hosting. Exact plan limits, existing site files
  and database settings remain unverified because account access is blocked.
- No production backup, production export, import, database cutover, DNS change,
  paid resource creation or deletion has been performed.

## Hosting compatibility

The current backend is Python/FastAPI, not PHP or Node.js. Hostinger documents
Python support on VPS hosting only. The owner reports a Web/Cloud subscription.
A MariaDB database on Web/Cloud hosting does not itself run the
Python API. Do not overwrite `ketan365.store` with static assets and claim a
complete migration.

Supported deployment choices must be verified against existing paid-for resources:

1. Existing Hostinger VPS: run the Python API and MariaDB there, behind HTTPS.
2. Existing Web/Cloud hosting: MariaDB can be the data destination, with the
   Python API on a compatible existing host, subject to private/TLS connectivity.
   Keeping the API on Render would leave part of the app dependent on Render.
3. A backend rewrite to a supported runtime is a separate, substantial project.
   Do not replace the backend with an incomplete port as part of data conversion.

Official references:

- https://www.hostinger.com/support/which-programming-languages-and-frameworks-are-supported-at-hostinger/
- https://docs.sqlalchemy.org/en/20/dialects/mysql.html

## Safe migration sequence

1. Establish authenticated Hostinger API/SSH access and inspect the exact plan,
   site, database version, existing files, existing database and backup support.
   Do not purchase or upgrade anything.
2. Verify recovery from a native Render PostgreSQL backup before cutover.
   Obtain a dump with the correct PostgreSQL client and restore it to a separate
   test database. A schema-only file or this source repository is not a backup.
3. Export the authoritative database using a single read-only repeatable-read
   snapshot. This tool requires all 37 application tables and the expected
   Alembic revision; unexpected schemas stop the export for review.
4. Create a **new empty** MariaDB database within the existing subscription.
   Never import into the existing site's live database. Determine server version,
   connection settings, available disk space, charset and import time limits.
5. Copy the private snapshot securely, outside `public_html`, then import.
   Keep the original snapshot unchanged and access-restricted. Do not commit
   it to Git or put it in a publicly downloadable ZIP.
6. Verify user login, permissions, receipt/issue operations, labour, trucks,
   workslips, bills, MIS, audit records, IDs, totals, attachments and exports.
   Do not create fake production stock or billing transactions.
7. Arrange a short maintenance window and stop application writes, including
   other clients and background jobs. Export again after writes stop; import
   into another new empty destination if a rehearsal was already imported.
   An earlier snapshot alone cannot include later source transactions.
8. Deploy the compatible API, set its database credentials securely, keep the
   existing secret key when appropriate, run migrations, check `/health`, and
   verify login and reports before switching traffic.
9. Reopen writes only on the verified destination. Preserve Render and its
   database. If writes have occurred on MariaDB, reconciling them is required
   before rolling traffic back; blindly reopening the old source loses changes.
10. Remove temporary narrowly scoped network access, retain backups privately,
    and observe the site. No deletion of the original database is authorized.

## Tool commands

Install `backend/requirements.txt`, then run from `backend/`. Supply
`SOURCE_DATABASE_URL` or `TARGET_DATABASE_URL` through secure environment
configuration. Never put passwords in chat, command arguments or Git.

```bash
python migrate_mariadb.py export /private/migration-backups/ht-final
python migrate_mariadb.py validate /private/migration-backups/ht-final
python migrate_mariadb.py import /private/migration-backups/ht-final --target-database EXACT_NEW_DATABASE_NAME
```

The target URL uses `mariadb+pymysql` (or `mysql+pymysql`) and
`charset=utf8mb4`. Use `localhost` when API and database share the Hostinger
server; use the supplied remote host only for a separately hosted API and verify
TLS and narrowly scoped network access first. Special password characters must
be URL encoded. Alembic now accepts percent-encoded credentials correctly.

Successful commands report table and row counts without credentials or row
contents. A missing manifest indicates an incomplete snapshot. The tool checks
snapshot hashes before target DDL, then copies parents before children, keeps
foreign keys enabled, uses strict SQL mode and verifies exact normalized values
before committing the data transaction. SQL NULL and JSON null remain distinct.
It copies password hashes and session versions without resetting user passwords.
Existing IDs are inserted explicitly; MariaDB continues AUTO_INCREMENT afterwards.

MariaDB DDL commits implicitly. On a failed import, empty new tables may remain;
the tool refuses to reset or reuse that database automatically. Preserve the
failure evidence and use another reviewed empty target. Checksums detect damaged
snapshots, but do not authenticate an untrusted snapshot; use only the private
snapshot created from the verified source.

Table options use InnoDB, utf8mb4, and a binary collation; datetime columns retain
microseconds and text columns use LONGTEXT. Existing PostgreSQL behavior is
retained through dialect-specific variants. A uniqueness collision under the
destination's string-comparison rules causes import failure; it is never resolved
by silently renaming or deleting records.

The logical snapshot covers the application's relational rows, not uploaded
attachment files, PostgreSQL-specific extensions, custom database objects or
sequence high-water marks above the largest existing ID. Back up and verify
attachment bytes separately and retain the native PostgreSQL dump. Confirm any
requirement to preserve deleted-ID sequence history before production cutover.

## Verification

`tests/test_mariadb_migration.py` checks Unicode, case-sensitive identifiers,
microseconds, exact Decimal values, long audit text, JSON/SQL nulls, damaged input,
incompatible input and target-name safeguards. The dedicated GitHub Actions
workflow provisions disposable PostgreSQL 16 and MariaDB 10.11 services to test
export/import, copied-user login, auto-increment and duplicate-import refusal,
followed by the full application test suite on MariaDB. These tests do not access
the production databases. Local SQLite checks and SQL compilation alone do not
prove a successful live migration.

Both CI workflows set `TZ=Asia/Kolkata`, matching receipt/issue work-date
validation and dashboard defaults. Otherwise, tests using `date.today()` on a
UTC runner disagree with the app after midnight in India. This changes the test
runner environment, not stored timestamps or the application's production clock.
