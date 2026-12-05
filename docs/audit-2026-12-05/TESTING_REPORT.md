# H&T Contract of FCI testing and release report

**Release update:** the tested application is now deployed as `b77b49c` after the user explicitly waived the verified-backup prerequisite for this release. See [current release verification](RELEASE_VERIFICATION.md). The readiness assessment below remains the pre-deployment audit snapshot; deployment does not certify the outstanding backup, contract acceptance or unexecuted checks.

Date: 5 December 2026 (IST).

NOT READY FOR PRODUCTION PROMOTION: verified production backup/recovery and governing contract acceptance are outstanding.

Repository base: `9445b2d3ea84bbcee0f39994bbeff733bc861615`. Development branch: `audit/complete-verification-20261205`. No production operational records, approved rates or historical bills were changed.

## Actual execution results

| Environment | Collected | Passed | Failed | Skipped |
|---|---|---|---|---|
| SQLite | 141 | 138 | 0 | 3 |
| PostgreSQL 16 | 141 | 140 | 0 | 1 |
| Vitest | 28 | 28 | 0 | 0 |
| Headless Chrome | 11 | 11 | 0 | 0 |

180 distinct automated cases, with 321 recorded executions across environments. These are execution observations, not claims that every category in the request was completed. Overall measured backend statement coverage: 90.26%.

Prepared: 180 automated case definitions and 16 separately tracked incomplete check groups. Actually executed assertions: 317 final environment observations; passed 317; failed 0; skipped 4. Pass percentage among executed observations: 100.00%; including skipped observations in the denominator: 98.75%. These totals exclude independent CI reruns to avoid inflating the register.

Retest evidence: 133 distinct final passing backend case definitions also appear as executed in earlier retained JUnit XML; 28 of them previously failed. This is a traceable minimum and excludes earlier runs without retained per-case XML. The original 25 frontend cases and the 11 browser checks were also rerun. Overlapping environment observations are not added as distinct cases. Open-check statuses are counted separately: BLOCKED: 6, NOT RUN: 6, PARTIAL: 3, SKIPPED: 1.

The initial Windows baseline collected 91 existing tests: 78 passed, 12 failed because timezone data was missing, and one OCR test was skipped. The first added defect reproductions produced 16 failures and one pass. The dated final results supersede those initial runs.

Critical backend statement coverage:

| File | Coverage |
|---|---|
| app/routers/bills.py | 85.78% |
| app/routers/workslips.py | 86.11% |
| app/security.py | 90.77% |
| app/services/billing.py | 98.21% |

## Independent CI verification

{
  "application_commit": "8015bc9ea3af98381cfcbf205b14b55c85d6cfd8",
  "workflow_run_id": 47494835347,
  "url": "https://github.com/fcifsdviramgam-lang/H-T-CONTRACT-FOR-FCI/actions/runs/47494835347",
  "backend_job_id": 145595483209,
  "frontend_job_id": 145595482860,
  "backend_job": "success",
  "frontend_job": "success",
  "postgresql_tests_passed": 140,
  "postgresql_tests_skipped": 1,
  "frontend_tests_passed": 28,
  "browser_tests_passed": 11,
  "python_dependency_scan": "passed",
  "npm_dependency_scan": "passed",
  "docker_build_passed": true,
  "docker_runtime_passed": true,
  "container_checks": [
    "PostgreSQL migrations",
    "database readiness",
    "SPA",
    "login"
  ],
  "production_deployed": false
}

Public health recheck at 2026-12-05T07:30:23.9422041Z: HTTP 200, body `{"status":"ok","app":"H&T Contract of FCI","version":"1.0.0"}`. This checks the existing live release, not the audit branch.

## Architecture and inventory

FastAPI, SQLAlchemy 2.0, Alembic, PostgreSQL 16; React 18/TypeScript/Tailwind PWA; openpyxl and ReportLab exports; local Tesseract OCR. Render runs one Docker web service with a separate PostgreSQL database.

`inventory.json` indexes 128 repository files, 95 routes and 37 ORM tables, including functions, source hashes, route dependencies and table definitions. Indexing is distinguished from exhaustive manual semantic review.

## Module verification

| Module | Evidence and remaining boundary |
|---|---|
| Authentication | Password change/reset, revoked sessions, suspension, temporary-password gate, rate limit and spoofed headers. |
| Administrator Dashboard | Automated summary/drilldown/filter tests and browser layout checks. |
| Field User Dashboard | Location filtering and browser exclusion of administrator controls. |
| User Management | Creation, module/depot access, suspension and password lifecycle tests; no production accounts changed. |
| Master Management | Creation and visibility tests. Not every unsupported edit/deactivate action is an implemented feature. |
| Contract Management | Master visibility, validity checks and historical rate revision tests; awarded contract acceptance blocked. |
| Receipt Operation | Wagon assignment, gang work, imports and physical reconciliation regression tests. |
| Issue Operation | Daily issue, truck/gang allotment, actual loading and access tests. |
| Railway Rake Management | Embedded operational records and synthetic 21/42/58/100-wagon rake imports. |
| Wagon Management | Optimistic wagon edits, assignment and receipt movement regressions. |
| Truck Management | Trip/allocation/import tests, contractor scope and linked vehicle validation. |
| Labour Management | Import, attendance and transfer tests; not a statutory wage certification. |
| Gang Management | Allocation, actual handling, historical membership and restricted reads tested. |
| Excel Upload | Existing preview, validation, duplicates and atomicity cases; 1,000/10,000-row acceptance not claimed. |
| Workslips | Partial quantities, rates, distance grouping, distinct trip charging, duplicate/concurrent generation and cancellation guards. |
| Contract Rate Management | Precision, periods, ambiguous definitions and historical rate snapshots; production rates untouched. |
| Bill Management | Totals, approved-source selection, cancellation, payment retries and actual PostgreSQL overpayment race tests. |
| Reports and MIS | Existing PDF/Excel/report filter tests, formula neutralization and PDF escaping; not every large report load tested. |
| Audit Trail | Existing action/revision tests plus logout; database-administrator tamper resistance was not certified. |
| Application Settings | Existing settings tests, database readiness and safer local configuration. |

## Defects and corrections

| ID | Severity | Cause | Correction | Files | Evidence | Final status |
|---|---|---|---|---|---|---|
| D01 | P0 | Password reset/change did not revoke existing tokens | Password-bound JWT fingerprint, session version and replacement token | security.py; routers/auth.py; routers/users.py | password_reset_revokes; password_change_revokes; logout_and_suspension | Corrected; targeted regression verified |
| D02 | P1 | Temporary-password restriction existed only in the frontend | Backend gate and working first-login UI | security.py; App.tsx | temporary_password_cannot; field user changes temporary | Corrected; targeted regression verified |
| D03 | P0 | Generic work APIs bypassed module permissions; contractor data was broadly exposed | Check operation module and contractor/depot scope | security.py; routers/operations.py; routers/contracts.py; routers/labour.py; routers/trucks.py | module_permission_enforced; field_views_follow_depot | Corrected; targeted regression verified |
| D04 | P0 | Mixed-distance workslips used one distance for all transaction weight | Separate calculation groups by recorded distance | routers/workslips.py | workslip_uses_each_transaction_distance | Corrected; targeted regression verified |
| D05 | P0 | Cancelled workslips and bills could be reapproved after releasing their links | Terminal cancellation; paid bills cannot be cancelled through a status edit | routers/workslips.py; routers/bills.py | cancelled_workslip; cancelled_bill; payment_retry | Corrected; targeted regression verified |
| D06 | P0 | Per-trip counts used handling-entry count and could charge split gang work twice | Count linked distinct units; reject unsupported custom or partial unit billing | routers/workslips.py | trip_rate_counts_distinct | Corrected; targeted regression verified |
| D07 | P0 | Competing workslip generation or payments could pass stale availability checks | PostgreSQL row locks, ordered generation locks and random document references | routers/workslips.py; routers/bills.py; services/references.py | parallel_workslip; parallel_payments | Corrected; targeted regression verified |
| D08 | P0 | A retried payment reference could repeat a committed payment | Deduplicate identical payment references under the bill lock | routers/bills.py | payment_retry_does_not_repeat | Corrected; targeted regression verified |
| D09 | P1 | Changing or cancelling a handling entry left its physical movement unchanged | Explicit links for new physical events; synchronized totals; protect unlinked legacy events | models.py; routers/operations.py; services/reconciliation.py; migration 0003 | physical_correction_and_cancellation | Corrected; targeted regression verified |
| D10 | P1 | Handling updates could silently overwrite another edit | Version requirement and consistent operation/transaction lock order | schemas.py; routers/operations.py | physical_correction; case_8_concurrent | Corrected; targeted regression verified |
| D11 | P1 | Arbitrary operation workflow strings were accepted | Allow only supported actions and enforce administrator checks | routers/operations.py | unknown_operation_workflow_action | Corrected; targeted regression verified |
| D12 | P1 | Invalid or overlapping rate definitions could silently select an arbitrary calculation | Validate units, modes, percentages and rate periods; reject ambiguity | schemas.py; routers/contracts.py; services/billing.py; routers/workslips.py | invalid_contract_rate; billing_rounding | Corrected; targeted regression verified |
| D13 | P1 | Health response stayed healthy when the database was unavailable | Read-only readiness query, generic 503 on failure | main.py | health_checks_database_readiness | Corrected; targeted regression verified |
| D14 | P0 | Offline retries could receive a different idempotency key or be sent by another user | Create the key before sending and preserve it; isolate owned drafts | services/api.ts; services/offlineQueue.ts; App.tsx | original key; isolates drafts | Corrected; targeted regression verified |
| D15 | P1 | Excel export treated untrusted text as formulas | Neutralize spreadsheet formula prefixes in all text fields | services/exports.py | export_neutralizes_untrusted | Corrected; targeted regression verified |
| D16 | P2 | Unescaped PDF markup could break report generation | Escape text before ReportLab paragraph processing | services/exports.py | pdf_escapes_user_markup | Corrected; targeted regression verified |
| D17 | P2 | Unicode passwords longer than bcrypt byte capacity produced server errors | Validate UTF-8 byte length before hashing | schemas.py | overlong_bcrypt_password | Corrected; targeted regression verified |
| D18 | P1 | Dependency scans reported six frontend packages and two Python advisories | Update compatible build/test tools and telemetry 1.45.2 | frontend/package*.json; backend/requirements.txt | npm-audit-final.json; python-audit-final.json | Corrected; targeted regression verified |
| D19 | P1 | High concurrency exhausted the pool between dependency/route stages | Asynchronous admission gate held through dependency cleanup | main.py | performance.json: bounded probes, zero errors | Corrected; targeted regression verified |
| D20 | P2 | Windows setup lacked timezone data and SQLAlchemy could drift into another release line | Include tzdata and retain documented SQLAlchemy 2.0 series | backend/requirements.txt | backend-final.xml; postgres-final.xml | Corrected; targeted regression verified |
| D21 | P2 | Compose supplied known fallback credentials and published PostgreSQL broadly | Require private environment values and bind local PostgreSQL to loopback | docker-compose.yml; .env.example | Source review; Docker runtime execution awaits CI | Corrected; targeted regression verified |
| D22 | P1 | Static fallback did not enforce that files remain under frontend/dist | Resolve and enforce the bundle directory boundary | main.py | static fallback rejects paths | Corrected; targeted regression verified |
| D23 | P2 | Structured API validation errors were not readable in the UI | Format field validation details; avoid queueing rejected requests | services/api.ts | shows server validation details | Corrected; targeted regression verified |
| D24 | P1 | Forged forwarding headers and parallel checks could bypass the login limiter | Use server-resolved client address, atomic reservations and bounded buckets | security.py; routers/auth.py | forged_forwarded_headers | Corrected; targeted regression verified |
| D25 | P2 | Dashboard filter intrinsic widths overflowed a 320px Linux browser | Constrain filter children and controls to available width; wait for data and fonts in the browser regression | pages/DashboardPage.tsx; e2e/application.e2e.ts | GitHub Actions narrow-screen regression | Corrected; targeted regression verified |
| D26 | P1 | The Linux runner inherited setuptools 79.0.1 with known advisories | Upgrade setuptools to at least 84.1.0 in CI and the application Docker image | Dockerfile; .github/workflows/verify.yml | CI pip-audit and Docker checks | Corrected; targeted regression verified |

## Unexecuted, partial and blocked work

| ID | Area | Case | Status | Reason |
|---|---|---|---|---|
| B01 | Backup | Production logical backup and integrity verification | BLOCKED | Free Render exports are disabled; external connections are disabled; no backup file supplied. |
| B02 | Recovery | Restore the production backup and reconcile historical records | BLOCKED | Requires B01 and an isolated restore. The local migration probe is not a production restore. |
| B03 | Deployment | Deploy the new audit branch and verify its live commit | BLOCKED | User explicitly requires backup/recovery before production deployment. |
| B04 | Contract compliance | Confirm awarded rates, amendments, deductions and tax treatment | BLOCKED | Tender MTF was available; executed contract, awarded percentage and amendments were not. |
| B05 | Contract compliance | Configure item-7 distance rounding/minimum and inclusive tax treatment | BLOCKED | Requires verified governing contract and mapping to existing production rate items; no rates were changed. |
| B06 | User acceptance | Authorized FCI representative accepts Receipt/Issue/billing workflows | BLOCKED | Requires domain representative and verified executed contract. |
| B07 | Production smoke | Authenticate production Administrator and Field User and compare historical reports | NOT RUN | No application accounts were supplied; no production operational writes were made. |
| B09 | Cross-browser | Edge, Firefox and Safari engine testing | NOT RUN | Only disposable Chrome was executed in this run. |
| B10 | Device testing | Actual Android, iPhone and tablet testing | NOT RUN | Viewport checks are not device installation or hardware validation. |
| B11 | Endurance | Sustained load, spike/recovery, populated-data stress and leak measurements | NOT RUN | Only short bounded concurrency probes were executed. |
| B12 | Security | Comprehensive OWASP ASVS/DAST penetration assessment | PARTIAL | Targeted adversarial tests and source/dependency scans do not establish full penetration-test coverage. |
| B13 | Rollback | Production application rollback and database disaster recovery | NOT RUN | No production release was performed. New migration deliberately refuses destructive downgrade. |
| B14 | OCR | Real Tesseract execution on this Windows host | SKIPPED | Tesseract is unavailable locally; parser and photo validation tests were executed. |
| B15 | Accessibility | Full keyboard/screen-reader/contrast audit for every page | PARTIAL | Semantic browser locators, password controls and layout checks were exercised; no full accessibility certification. |
| B16 | Coverage | Exhaustive semantic review and test of every source function | PARTIAL | All source files were inventoried; targeted source review and measured coverage leave documented untested paths. |
| B17 | Volume testing | 1,000 and 10,000-row import acceptance and large-report memory tests | NOT RUN | Existing safety caps remain. Synthetic 21/42/58/100-wagon imports were exercised. |

## Production and release gate

The previously observed live release is `9445b2d`, deployment `dep-dc9g9eivcj2c739s4e7g`. Its health endpoint was verified earlier through the user browser. This report does not claim the audit branch is live. The free database dashboard disables recovery/export and external traffic. The dashboard showed expiry on 2 January 2027. No paid resources or networking changes were made.

Migration `0003_session_movement` adds session revocation and nullable physical-event links. A local PostgreSQL probe applied it to the previous release schema and preserved a synthetic sentinel row. It does not prove a production backup restore. Existing unlinked historical physical entries require source reconciliation before correction; no guessed links/backfill are created. Existing tokens require a fresh sign-in after release.

Before release: obtain an encrypted production dump, restore it separately, compare row counts and key historical records, verify governing contract configuration, confirm the recorded CI checks remain current, and only then promote the exact tested commit. Monitor the Render deploy to Live and check `/health`, login, assets and historical read-only reports. No dummy production transactions.

Rollback is an application-artifact operation after compatibility checks; never restore a test database over production or run a destructive Alembic downgrade. Migration 0003 deliberately refuses a destructive downgrade. Production rollback/disaster recovery remains untested.

Independent CI verification: {"application_commit": "8015bc9ea3af98381cfcbf205b14b55c85d6cfd8", "workflow_run_id": 47494835347, "url": "https://github.com/fcifsdviramgam-lang/H-T-CONTRACT-FOR-FCI/actions/runs/47494835347", "backend_job_id": 145595483209, "frontend_job_id": 145595482860, "backend_job": "success", "frontend_job": "success", "postgresql_tests_passed": 140, "postgresql_tests_skipped": 1, "frontend_tests_passed": 28, "browser_tests_passed": 11, "python_dependency_scan": "passed", "npm_dependency_scan": "passed", "docker_build_passed": true, "docker_runtime_passed": true, "container_checks": ["PostgreSQL migrations", "database readiness", "SPA", "login"], "production_deployed": false}
