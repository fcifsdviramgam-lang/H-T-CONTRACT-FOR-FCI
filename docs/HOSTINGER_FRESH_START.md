# H&T Contract: fresh MariaDB setup for ketan365.store

The owner requested a fresh start: create a new database with no copied Render
records, users, passwords, masters, attachments or transaction history. Existing
Render data must remain intact. Database export/import tools are removed from
this change. Source-database export access is no longer a prerequisite.

## Hosting

The owner has Hostinger Web/Cloud hosting. The Python/FastAPI API still needs a
compatible server, such as its existing Render service. A MariaDB database on
Hostinger does not run the Python API. Before configuration, verify that the
existing Hostinger plan provides database capacity and secure remote connections
from the chosen API host. Do not purchase or upgrade resources.

Hostinger account tools are unavailable in this session and dashboard sign-in
did not succeed, so the destination database and connectivity remain unverified.
No live database has been created or switched by this change.

Official hosting reference:
https://www.hostinger.com/support/which-programming-languages-and-frameworks-are-supported-at-hostinger/

## Deployment procedure

1. Inspect the existing `ketan365.store` website and hosting plan through an
   authenticated API or SSH connection. Record the existing configuration for
   rollback before changing the API host or website configuration.
2. Create a **new, separate, empty MariaDB database** within the existing plan.
   Never clear, drop, reset or reuse an existing site's database for this setup.
3. Configure the Python API with the new `DATABASE_URL`, using
   `mariadb+pymysql` and `charset=utf8mb4`. Verify the actual target database name,
   TLS settings and narrowly scoped remote connection access. Keep credentials
   in private environment settings. URL encode special password characters.
4. Configure a new `SECRET_KEY` and the initial administrator settings:
   `DEFAULT_ADMIN_USERNAME`, `DEFAULT_ADMIN_PASSWORD`, `DEFAULT_ADMIN_NAME` and
   `DEFAULT_ADMIN_EMAIL`. Remove any inherited `ADMIN_RECOVERY_PASSWORD` setting
   from this fresh deployment. Do not copy existing user/password records.
5. Install the backend requirements, run `alembic upgrade head` against the
   verified new MariaDB database, and start the application. Existing startup
   code creates the configured administrator and basic roles, permissions,
   activity types and application settings. No contractors, depots, gangs,
   trucks, rates, receipts, issues, workslips, bills or payments are seeded.
6. Verify `/health`, new administrator login, empty operational registers and
   zero business totals. Add the user's real master data and approved rates
   through the application after launch. Do not add sample production records.
7. Connect `ketan365.store` to the verified API configuration and check login,
   permissions and reporting. If needed, restore the previous website/API
   configuration; preserve any new records entered after launch.
8. Keep the original Render database intact. A fresh start does not authorize
   deleting historical records, stopping unrelated services or buying hosting.

The API must remain available on compatible hosting; the database location alone
does not remove that requirement. Production launch is blocked until Hostinger
access and secure API-to-database connectivity are verified.

## Verification

The dedicated fresh-start CI provisions an empty MariaDB 10.11 database, applies
all Alembic migrations, confirms every application table is initially empty,
checks startup creates only setup records and the new administrator, verifies
login and confirms a second startup creates no duplicates. The smoke check is
restricted to loopback `ht_test_*` databases and never imports source data.

MariaDB runtime support is unchanged from the previously tested implementation:
InnoDB, utf8mb4 binary collation, DATETIME(6), LONGTEXT and the PyMySQL driver.
The earlier full application suite passed 148 tests on MariaDB and 150 tests on
PostgreSQL. The fresh-start check independently verifies an empty installation.
