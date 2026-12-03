# H&T Contract for FCI — audit and repair report

Prepared 3 December 2026 (India). Branch: `testing/fci-complete-audit`.
Baseline production source: `6e8f333c995a04d2068cbc0e5337f8f77d430312`.

## Release decision

**Hold production release.** This audit has changed the dedicated branch and
disposable local QA databases only. Production has received no test entries,
financial approvals, schema changes or deployment from this audit.

The user has now supplied the 84-page Gandhidham MTF dated 24 April 2025 and
confirmed it is the governing reference. See the
[MTF follow-up review](MTF_GANDHIDHAM_REVIEW.md) for cited rules, the narrow
unit fixes and additional financial mapping required. The awarded percentage,
acceptance/work order and effective dates remain pending. A verified production
backup location has not been supplied; the local restore rehearsal does **not**
verify a production backup. Contractual acceptance and release remain incomplete.

Existing production URL: https://h-and-t-contract-fci-un0p.onrender.com
The existing `/health` endpoint returned `status: ok`; this is a public,
unauthenticated availability check, not proof of production data integrity or
administrator/field workflows on the repaired release.

## Scope and evidence

Inspected the 12 existing UI modules, 13 API routers, models, migrations,
authentication, exports, deployment files and dependencies. The application uses
React/TypeScript/Vite, FastAPI, SQLAlchemy/Alembic and PostgreSQL. No new business
module or external AI service was introduced.

The final machine-readable totals, coverage and API-handler inventory are in
[test-summary.json](audit-evidence/test-summary.json). Browser scenario groups
are listed individually in [browser.json](audit-evidence/browser.json).
API-handler coverage means the handler body was reached; it does not mean every
branch or business rule was exhaustively proven.

The following table records the completed **pre-MTF audit run**. Current MTF
follow-up validation is recorded separately in
[mtf-follow-up.json](audit-evidence/mtf-follow-up.json); receipt of the MTF does
not turn the earlier synthetic checks into contractual acceptance.

| Pre-MTF audit check | Recorded result |
|---|---|
| PostgreSQL backend | 69 passed, 0 failed |
| SQLite backend | 68 passed, 0 failed, 1 PostgreSQL-only skip |
| Frontend unit/regression | 14 passed, 0 failed |
| Browser | 25 scenario groups passed, 0 failed |
| API handler functions | 74 of 74 exercised |
| Backend statement coverage | 89.85% PostgreSQL, 89.83% SQLite |
| Dependency audits | 0 known findings returned by both final scans |
| Production release | Blocked by the three acceptance groups below |

There are 108 unique named checks/scenario groups and 176 passed executions
across the two databases, frontend and browser, plus one skip. Migration,
container and benchmark assertions are recorded separately and not added to
inflate those totals. Runtime source hashes are recorded in
[tested-source-sha256.json](audit-evidence/tested-source-sha256.json).
The final container smoke test also verified built asset delivery, administrator
login, authenticated profile access and unauthenticated finance rejection.

Baseline: 23 backend tests and 3 frontend tests passed. Added tests reproduced
33 failing regression checks before their corresponding repairs. This count
includes two billing-unit parameterizations and excludes a test-harness error
and an incorrect initial-status expectation. The final test totals count named
test cases/scenario groups, not each assertion, button click or repeated retry.

All data, rates, bills and payments used for mutation tests were synthetic.
Tests ran against automatically created disposable SQLite files and PostgreSQL
16 on loopback. PostgreSQL tests refuse a non-loopback host or database name
outside `fci_test_`. Existing databases are not accepted by the destructive test
fixture unless explicitly designated as disposable QA databases.

## Module status

“Pass” below applies to the listed executed software checks. Official contract,
statutory and physical-device acceptance is tracked separately.

| Area | Executed checks | Repairs | Final status |
|---|---|---|---|
| Administrator | Login, privileged endpoints, last-admin safeguard, field review | A01–A04 | Covered checks pass |
| User Management | Create, suspend/reactivate, password change/reset, live permission revocation | A02–A04, A09 | Covered checks pass |
| Receipt Operation | Physical/handling separation, multiple gangs/trucks, corrections, submit/verify, offline mobile entry | A05–A08, A10–A12, A31–A35 | Covered checks pass; official activity mapping pending |
| Issue Operation | Gang/truck/wagon references, multiple activities, submit/verify, workslip/bill chain | Same operational controls | Covered checks pass; official activity mapping pending |
| Labour Management | Gang/member creation, transfer, individual/bulk attendance, productivity, allocation/release | A06, A25–A27, A34, A37 | Covered checks pass |
| Truck Management | Registration, conflicting trips, capacity/weights, unloading shortage, completion/release | A06, A08, A34 | Covered checks pass |
| Wagon/Rake Handling | Partial/excess quantities, Excel import, optimistic edits, 42-wagon partial rake | A05–A08, A38 | Covered checks pass; no expected quantity substituted for actual |
| Workslip Management | Eligibility, partial/count units, composites, correction refresh, immutable approval, exports | A13–A24 | Software checks pass; contractual acceptance blocked |
| Bill Management | Eligibility, duplicate claims, exact totals, payment-derived status, paid-history protection | A18–A22, A36 | Software checks pass; contractual acceptance blocked |
| Contracts & Rates | Validity, units/modes, effective revisions and historical snapshots | A15–A18, A24, A35 | Synthetic arithmetic passes; MTF/SOR verification blocked |
| Reports & Dashboard | 14 report selectors, search/date totals, matching exports, scopes, financial filters | A28–A30 | Covered checks pass |
| Settings & Masters | Five UI creation forms, lookups, custom activity/settings API, change audit | A06, A37 | Covered checks pass |
| Audit Trail & read-only assistant | Previous/revised values, reasons, privileged read access, cancellation exclusion | A07, A37, A39 | Covered checks pass |
| Database | Foreign keys, rollback, concurrent writes, unique claims, migrations and restore hashes | A05–A12, A20, A23, A40 | Local checks pass; production backup verification blocked |
| Security | Backend permissions, JWT revocation, temporary password gate, path/export injection, dependency audits | A01–A04, A09, A13–A14, A32, A39 | Executed checks pass; coverage limits remain below |
| Deployment | Frontend build, Python 3.11/Node 22 container, migrations/startup/health locally | A40 | Local validation passes; production deployment held |

## Documented correction groups

The following 40 groups describe implemented corrections, rather than claiming
that every possible defect has been found. Some were reproduced by failing
regressions; others were found during source review and checked through API,
browser, dependency or migration tests.

| ID | Problem/root cause | Implemented correction and evidence |
|---|---|---|
| A01 | An empty assigned-location list granted access | Empty scopes deny; scoped dashboard, masters and operational reads. `test_audit_regressions`, `test_reporting_regressions` |
| A02 | Password reset left previously issued JWTs valid | Password-hash fingerprint in JWT; change/reset revokes older tokens. Auth regressions |
| A03 | Temporary-password restriction existed in the UI only | Backend permits only profile/password change until completed. Auth/API and browser checks |
| A04 | Existing sessions could retain revoked module access | Every operational request checks current permissions and depot. Permission regression |
| A05 | Foreign wagon/trip/rake references could cross operations | Validate active references, operation, contractor, commodity and location before writes. Integrity regressions |
| A06 | Lookup/resource scope and active-reference checks were incomplete | Shared contractor/gang/operation scopes and context validation. API/field browser checks |
| A07 | Quantity edits changed handling rows without changing physical totals | Explicit physical-source linkage, atomic synchronization and draft-workslip refresh; original audit retained. Correction regressions |
| A08 | Cancellation left quantities/resources active; arbitrary workflow strings were accepted | Validate transitions, exclude cancelled sources, propagate cancellation and release resources. Cancellation/report regressions |
| A09 | Last active administrator could be disabled | Reject disabling the final active administrator. Integrity regression |
| A10 | Stale edits could overwrite newer values | Version/timestamp checks, mandatory preconditions (HTTP 428 if absent), conflict response 409. Concurrency and omission tests |
| A11 | A reused request key could conceal different data | Replay validates actor and critical original fields; changed payload conflicts. Idempotency regression |
| A12 | Concurrent document creation/eligibility checks could race | PostgreSQL transaction advisory write lock plus unique indexes; independent-session concurrent tests |
| A13 | SPA fallback could read paths outside frontend assets | Resolve and contain requested paths. Static traversal regression |
| A14 | PDF markup and Excel formulas were interpreted from user text | Escape PDF text; force text for spreadsheet strings. Export security regressions |
| A15 | Percentage-of-SOR was treated like percentage-above-SOR | Distinct FIXED, SOR_PERCENT and SOR_OF_PERCENT calculations. Synthetic percentage tests |
| A16 | Displayed per-100/per-1000 quantities disagreed with calculated amounts | Return converted billing units consistently with line arithmetic. Parameterized unit tests |
| A17 | Distance grouping could apply the last distance to other movements | Group by each movement distance and validate MT-km input. Distance regression |
| A18 | Bill/claim context could mismatch contractor, depot, period or contract validity | Validate source and selected context; reject ineligible selections. Financial regressions |
| A19 | A bill could be marked paid without payment records | Payment records derive partial/paid status. Financial regression |
| A20 | A paid bill could be cancelled and its workslip claimed again | Protect paid bills and enforce unique active bill/workslip link. Financial/concurrency tests |
| A21 | Cancelled workslips could reopen after releasing source links | Cancellation is terminal; require a new eligible claim. Financial regression |
| A22 | Approved source weight/quantity could silently alter approved finance | Block source changes tied to verified/approved/billed workslips. Source protection regression |
| A23 | Composite exclusions and count-unit duplication could be bypassed with separate claims | Check configured exclusions across active claims and full count-unit eligibility. Financial/additional regressions |
| A24 | Draft financial quantities and historic rates lacked safe correction semantics | Refresh permitted draft links at snapshot rates, protect immutable history, bound rate periods. Draft correction and rate tests |
| A25 | Bulk actual allocation duplicated a total across targets | Derive the recorded source split; reject ambiguous totals instead of inventing distribution. 400/350/250 regression |
| A26 | Gang hours counted overlapping handling intervals repeatedly | Merge elapsed intervals while preserving activity bags. Overlap regression |
| A27 | Productivity loaded all transaction objects with repeated related queries | SQL aggregation and batched gang/activity/time queries. Dataset benchmark |
| A28 | Search/date filters disagreed with totals and exported rows | Shared filtering/totals; wagon date filtering and export limits. Reporting regressions |
| A29 | Dashboard scopes and financial filters were inconsistent | Shared scope queries; bills filtered through eligible source workslips. Dashboard regression |
| A30 | Large registers produced unbounded/N+1 responses | Eager relationships, bounded pagination and UI page controls. Before/after benchmarks |
| A31 | Administrator modules were inaccessible from mobile navigation | Expose all authorized tabs in the scrolling mobile navigation. Browser viewport checks |
| A32 | Offline retries changed keys or mixed users; HTTP rejection could look queued | Preserve original keys/owner, queue network uncertainty only, retain failed drafts. Frontend regressions and real offline browser check |
| A33 | Repeated saves/session changes caused request races | Immediate form latch, coalesced pending writes, cancellation/timeouts, original-session ownership. Frontend regressions |
| A34 | “Complete” copied planned/loaded bags into actual quantities | Prompt for actual completed/unloaded quantities; preserve shortage. Browser tests at 1000/1200 and 700/1000 |
| A35 | Refresh discarded entries; hardcoded validity dates and zero tax defaults hid user intent | Per-user/module browser drafts, explicit contract/rate/bill dates, blank tax fields inherit contract defaults. Browser refresh/form checks |
| A36 | Fractional paise could be silently rounded by database storage | Validate payment amount to two decimal places. Payment precision regression |
| A37 | Some master/settings/attendance changes lacked audit records | Record actor, previous/revised values and request IP in the same transaction. Inventory/API checks |
| A38 | Spreadsheet input/resource limits were incomplete | Bounded read/expanded ZIP/row counts, validated quantities, read-only workbook and defused XML dependency. Import tests/build |
| A39 | Dependency advisories and ancillary security/error handling were incomplete | Updated frontend tooling and pip; bounded login identity memory, trusted client IP, restricted CORS, sanitized DB errors and active-only assistant queries. Audits/regressions |
| A40 | Schema/runtime setup lacked release evidence | Additive provenance/uniqueness migrations, locked Python dependencies, tested runtime without compiler packages, restore rehearsal and documented rollback. Migration/container evidence |

Primary changed files are enumerated in
[changed-files.txt](audit-evidence/changed-files.txt). New regression files cover
operational/auth, exports, financial calculations, integrity edges, reporting,
additional audit cases, endpoint inventory and real PostgreSQL concurrency.

## Financial verification and limits

All software amounts use `Decimal`; frontend money subtraction/display uses
integer paise. Exact financial decimals are retained in exports. Synthetic
controls cover above/below/of-SOR, billing unit conversion, distance, rounding,
tax/deductions, partial claims, workslip/bill duplication and payment retries.
The browser receipt/issue chain reconciled 2,000 handling bags to ₹2,500 using
an explicitly synthetic ₹125 per 100 bags. This is not an FCI approved rate.
Separately parsed PDF and Excel exports of the synthetic workslip and bill
contained the same document numbers and ₹2,500.00 totals as their database
records; see [export-content.json](audit-evidence/export-content.json).

The following require approved documents and FCI confirmation before acceptance:

1. MTF clauses, effective Schedule of Rates, accepted tender percentage meaning,
   contract amendments/extensions and the role of contract-wide SOR modifiers
   versus explicitly configured activity percentages.
2. Activity code/category mapping, composite exclusions and separately payable
   activities, including piling/de-piling/wafery and transportation slabs.
3. Fractional/count/custom billing-unit rules, distance evidence, rounding,
   minimum charges, GST/TDS applicability and bases, recoveries and penalties.
4. Authorized verification/approval/reversal roles and approved workslip/bill
   layouts, signatures and statutory labour/wage rules. Productivity metrics do
   not determine wages. Automatic CUSTOM-unit billing is blocked pending an
   explicit approved quantity rule.

The MTF receipt and percentage meaning are now verified against pages 15/81/83.
The follow-up review identifies inclusive-GST, weight/height variants, item 7
slabs and item-specific bundling as financial mapping gaps that must be resolved
before release. It supersedes any earlier “MTF not supplied” status.

## Database migration, backup and rollback

[migration-restore.json](audit-evidence/migration-restore.json) records two
independent restores of a synthetic PostgreSQL backup. Across 37 tables and
121,942 rows, all pre-existing row hashes matched before/after restoration and
after migrations. No historical linkage was guessed or backfilled.

- `0002_link_physical_sources`: nullable, uniquely indexed reference from a new
  physical event to its handling transaction. Historical null links remain
  unchanged; an ambiguous legacy physical correction/cancellation returns 409
  pending reviewed reconciliation.
- `0003_financial_uniqueness`: unique active bill/workslip claim and payment
  reference per bill. Existing duplicates make the migration fail for review;
  it never deletes or merges them automatically.
- Migrations were applied to local QA only. Production has neither a verified
  backup nor new migrations from this audit.

Use [RELEASE_RUNBOOK.md](RELEASE_RUNBOOK.md). Never run `alembic downgrade base`
or reset production. Provenance downgrade intentionally refuses to discard
linkage. A data rollback requires restoration into a separate database and
review of writes since the backup, not overwriting current history.

## Performance

Dataset: 100 synthetic field accounts, 500 trucks, 100 gangs, 1,000 wagons,
50,000 handling transactions, 50,000 physical events and 10,000 workslips.
Baseline and repaired code queried the restored equivalent dataset. Each row
below is the median of three local samples; this is not a production SLA, load
capacity claim or 100-user simultaneous benchmark.

| Check | Before ms | After ms | SQL queries before → after | Comparison |
|---|---:|---:|---:|---|
| Dashboard summary | 965.92 | 78.71 | 21 → 21 | Same dataset; aggregate quantities in SQL |
| Gang productivity | 1512.83 | 99.14 | 103 → 6 | Same 100 result gangs |
| Operation list | 71.05 | 16.27 | 107 → 4 | Same 100 operations |
| Workslip full function | 6259.33 | 1176.75 | 10005 → 21 | Same 10,000 serialized rows; local Python function |
| Default workslip HTTP list | 7701.39 | 23.91 | 10007 → 4 | 10,000 old rows versus 200-row new page; **different response sizes** |
| Truck lookup | 15.82 | 15.72 | 2 → 3 | Same 500 trucks; no material speed claim |

Raw sanitized samples: [before](audit-evidence/benchmark-before.json) and
[after](audit-evidence/benchmark-after.json). Concurrent-write tests used
independent DB sessions: 20 operation creates, 20 retries of one request, stale
edits, competing workslips/bills and identical payment retries. The write lock
serializes operational mutations to preserve existing count-based numbering;
it is a deliberate throughput tradeoff that needs production monitoring.

## Security and remaining acceptance work

The dependency evidence reports the executed `npm audit` and `pip-audit`
results. Before repair, npm reported six findings (two critical, one high,
three moderate); the Python environment reported 12 advisories for pip 25.0.1.
Tooling was upgraded and re-audited. These scans cover known dependency
advisories, not a claim that all application vulnerabilities are impossible.

Material release/compatibility notes:

- Existing JWTs lack the new password fingerprint; users must sign in again
  after release. No production password was retrieved, exposed or reset.
- API clients editing handling records must send `expected_version`; gang/trip
  edits must send `expected_updated_at`. Missing preconditions return 428.
- Legacy offline drafts without an owner are retained under the anonymous
  partition and are not silently assigned to another signed-in user.
- Browser form drafts are partitioned on the same device by account/module;
  clearing browser storage can remove unsaved local drafts. A confirmed server
  save and a queued offline save are distinct outcomes.
- The local login limiter is bounded and per process; multi-instance perimeter
  rate limiting and sustained distributed-load testing were not certified.
- Report rows are paginated after filtering and exports cap at 10,000 rows;
  very large unfiltered report materialization remains a performance limit.
- Mobile checks used Chromium viewport emulation, not physical Android/iOS
  devices or Safari. Physical printing and official-format/signature acceptance
  remain unverified. Statement coverage is not 100% branch coverage.
- The existing free Render database/storage lifecycle and retention must be
  checked before release. No paid services were purchased or provisioned.

Blocked acceptance groups: approved contractual documents/rules; verified
production backup and restoration; deployment/post-deployment authenticated
checks and historical-data comparison. Physical-device/Safari and physical
printing acceptance were not executed. The application is **not** declared
fully accepted or newly deployed by this report.

## Reproduce and review

Install `backend/requirements-dev.in` in a disposable venv and run `pytest tests`
from `backend`. Default tests create a disposable SQLite file. For PostgreSQL,
provide a loopback `FCI_TEST_DATABASE_URL` with a `fci_test_` database name; the
fixture destroys/recreates its tables. Never point it at a real database.
Run `npm ci`, `npm test` and `npm run build` in `frontend`.

The scripts under `scripts/qa_*` restrict mutation testing to loopback QA,
generate sanitized evidence and keep credentials/dumps outside Git. Use an
empty QA database and separately archived baseline source for the migration
and dataset rehearsal. The browser script must target a disposable
`fci_test_ui_` service. Credentials, raw logs and backup archives are not in
this public repository.

Code commit: [`257b7d420ed3976e40173a158c82bf998a694514`](https://github.com/fcifsdviramgam-lang/H-T-CONTRACT-FOR-FCI/commit/257b7d420ed3976e40173a158c82bf998a694514).
MTF unit follow-up: [`00cb9f2ac5823307aa5ae55d6022b3c4927c0fe1`](https://github.com/fcifsdviramgam-lang/H-T-CONTRACT-FOR-FCI/commit/00cb9f2ac5823307aa5ae55d6022b3c4927c0fe1).
The report and sanitized evidence are committed separately; review the draft PR
before release.
