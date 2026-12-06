# H&T Contract of FCI: implementation and release assessment

Date: 6 December 2026 (IST). Scope: the checkout of `fcifsdviramgam-lang/H-T-CONTRACT-FOR-FCI` and the user supplied 84-page Gandhidham MTF. This report distinguishes implemented work from documented gaps. No production operational or financial record was changed.

## Existing application assessment

The repository contains a FastAPI/SQLAlchemy/Alembic backend, React/TypeScript frontend, PostgreSQL schema, rate, operation, workslip and bill modules, exports and prior automated tests. It is one contractor deployment with ADMIN and FIELD_USER roles; it does not yet provide the six requested business roles or tenant-isolated SaaS architecture. The current Render service `srv-dc8jdju7bikc738nu8b0` uses a Docker image from `main`, automatic commit deployment, and a separate free PostgreSQL 16 instance `dpg-dc8jdam7bikc738nta80-a`. Render reported deployment `dep-dc9vs3qvcj2c73d15t4g` at commit `e18728a` as Live when inspected. `main` was at `4984b09` in this checkout, so Live and repository head were not assumed to be identical.

The Render service lists `DATABASE_URL` and authentication settings by name; their values were not read. The database has an empty external IP allowlist. The hosted Render read-only query therefore could not inspect its `alembic_version`. The prior audit says no production backup or restore was verified; this review also could not create one. No network rule, paid plan or database setting was changed.

## Changes made on the review branch

| Area | Change | Verified boundary |
|---|---|---|
| Master data and contract visibility | Master endpoints now settle independently. Successful contract/depot/contractor responses remain usable when another list fails. A failed refresh preserves the current user's last known data and shows which lists failed. A session can finish signing in when one master list is unavailable. Token and request checks prevent an older request from overwriting a different session. | Frontend regression exercises a contract in Receipt, Issue, Workslip, Bill and Contract settings after a siding failure; a later contract refresh failure retains that list. |
| MTF traceability | Added an 18-column, 55-row source matrix: 36 service/subservice rows covering numbered Price Bid items 1–31 plus 19 cross-cutting controls. Blank rates and ambiguous units are marked for authorized configuration. | Tender PDF page citations and rates checked from the supplied file; no award-specific effective rates activated. |
| Item 7 calculation | Added a standalone Decimal calculator taking four supplied base rates, certified loaded distance, loaded MT and awarded percentage. It applies the tender's progressive slabs and page 81 minimum/half-km distance rule. | Twelve unit cases pass, including the brief's 20 MT/15 km example at illustrative 120% = ₹2,185.20. It is not connected to workslip generation or rate storage. |
| Truck capacity | Trip create/update now reject bag or MT loads above a configured vehicle limit. Dispatch requires a recorded net weight when an MT limit exists. | API regression for excess bags, excess MT, missing dispatch weight and an at-limit dispatch; vehicle document verification is still missing. |
| Receipt bag ledger | Structured wagon → truck, wagon → platform and platform → truck transfers use a single handling entry per movement. Wagon and platform balances reject overdraw; request keys reject replay. Administrative reversal keeps an audit record and requires downstream transfers to be reversed first. | API regression records 800 direct, 400 to platform and 400 from platform, leaving 1,200 unique wagon bags moved and zero wagon/platform balance. This ledger is limited to receipt wagons and these three locations. |

Migration `0005_bag_transfer_ledger` adds the linked transfer table without rewriting historical entries. No production rate, tax, payroll or bill value was changed. These changes are staged on a review branch, not on production `main`.

## MTF rate and operational validation

The [source review](MTF_2025_SOURCE_REVIEW.md) and [compliance matrix](MTF_2025_COMPLIANCE_MATRIX.csv) cite the user supplied PDF. Item 1(b) at page 63 has base SOR ₹282 per 100 bags for the up-to-50 kg category; the brief's illustrative 1,000 bags at 120% equals ₹3,384. Item 7 at page 67 has ₹46.90/MT for the first 5 km, then ₹5.78, ₹3.05 and ₹0.57 per loaded MT/km for the three successive ranges through 40 km. The 15 km/20 MT base example equals ₹1,821. Page 81 requires loaded-distance payment and distance rounding. Page 82 addresses weighment and included charges. These are verified tender terms, not a verified accepted percentage.

The PDF has blank rate cells for several services. Page 76 Item 19(A)(ii)(d) has conflicting height wording. Item 25's unit is unclear under the printed column heading. No award letter or corrigenda were available. All such cells remain unconfigured. The generic application `PER_MT_KM` path calculates a flat amount and is not a correct Item 7 implementation. Contract rate storage, WorkslipItem snapshots and the bill tax path need a reviewed, versioned Item 7 integration before any such charge is certified.

The new ledger counts physical stock when bags leave the wagon, while each handling step retains its activity volume. Its opening ceiling is the wagon's **planned** bag count, not a verified physical count. A wagon with legacy physical entries cannot be silently migrated into the ledger. Truck destinations use the selected truck, but ledger quantities are not yet tied to individual truck trips, vehicle capacity checks or weighbridge evidence. Other location types and issue operations remain outside this ledger. Existing workslip and rate tests do not certify these new transfer paths.

## Requested acceptance cases

| Brief case | Current evidence | Status |
|---|---|---|
| 1 Contract visibility | Backend creation/Receipt/Issue test and new frontend five-module partial-refresh test | Local software path verified; production activation not exercised |
| 2 Direct 1,000-bag Item 1(b) | Source rate and arithmetic checked; generic handling test exists | Award-specific rate configuration and included-charge test pending |
| 3 Item 7 transport slabs | Twelve calculator unit tests include ₹2,185.20 example | Workslip/rate-version integration pending |
| 4 Duplicate billing | Existing workslip/bill link and concurrency tests in the full SQLite suite | Local tests pass; PostgreSQL concurrency not rerun here |
| 5 1,200-bag wagon/platform balance | New linked transfer ledger and reversal regression: 800 direct, 400 via platform, 1,200 unique, wagon/platform balances zero | Local receipt path verified; truck-trip and dispatch reconciliation pending |
| 6 Excess truck dispatch | New create/update API cap check and targeted regression | Configured limits enforced; authoritative document verification and missing-capacity gate pending |
| 7 Historical rate protection | Existing rate revision and snapshot test | Local test passes; production rate history not inspected |
| 8 Gang overlap | Existing conflict test | Local test passes |
| 9 ₹50,000/₹40,000 profitability | No owner profit and expense ledger | **Not implemented** |
| 10 ₹100,000/₹60,000 payment | Existing bill payment and outstanding tests | Local test passes; production receivables not inspected |
| 11 Field rate authorization | Existing backend administrator gate tests | Local test passes |
| 12 Tenant isolation | No tenant key or six-role organization model | **Not implemented** |

## Financial and security status

The standalone Item 7 function uses `Decimal`, applies the supplied percentage once and rejects unpriced distances above 40 km. It does not determine whether a trip is contractually eligible. Workslip integration, inclusive-GST treatment, distance certification and FCI approval remain open. No current wage/EPF/ESI or GST percentage was inferred. No expense, profit or payment reconciliation module was added in this branch.

The source uses backend role checks and location scoping, but the requested multi-contractor tenant isolation has not been designed or tested. The new ledger read enforces operation access, creation uses existing contractor and location validation, and reversal uses the administrator verification route. The prior [security audit](audit-2026-12-05/SECURITY_REPORT.md) describes targeted checks and remaining risks. Current `npm audit` and `pip-audit` scans each found zero known advisories in their scanned dependency sets. A production backup/restore and source-to-production schema verification remain release blockers.

## Test and deployment record

- Frontend: `npm run build` passed and `npm test` passed 29 tests across seven files after the regression was expanded to assert all five modules. `npm audit --audit-level=high` reported zero advisories at scan time.
- Backend: the full local SQLite suite passed **156**, skipped **2**, failed **0** after the ledger work. The focused ledger regression also passed after the reconciliation update. The previous branch CI run passed PostgreSQL tests before this ledger change; this change still needs its own PostgreSQL CI run.
- Migration: a disposable SQLite database upgraded to `0005_bag_transfer_ledger` from both a fresh schema and a simulated older schema without the table. This does not verify a production migration.
- Database backup/restore: unavailable and unverified. Production smoke after this branch: not run. Production deployment: **not performed**.

## Next business and engineering priorities

1. Obtain the executed award, accepted uniform SOR percentage, approved route distances and amendments. Associate each approved rate version with its source clause, page, location, weight band, eligibility and effective dates. Require review before activation.
2. Provide a secure production backup and restore path. Restore to an isolated PostgreSQL 16 database, compare schema version and historical row counts and test an application startup against that copy before any production promotion.
3. Integrate Item 7 as versioned four-slab contract data with certified route evidence, a workslip calculation snapshot, inclusive-tax treatment review and duplicate-charge checks. Test distance boundaries, corrections and historical bills on PostgreSQL.
4. Extend the receipt bag ledger to individual truck trips, capacity and weighbridge evidence; add godown/stack and issue-side movement, verified opening counts and reviewed corrections for non-ledger historical rows.
5. Add expense allocation, payroll bank-payment confirmation and receivables before presenting an owner profitability dashboard. Keep earned, billed and paid amounts distinct.
6. Plan tenant isolation and role expansion only after the single-contractor data and billing model is reliable; do not open public signup until cross-tenant tests and security review pass.

The branch can be reviewed safely. Promoting it to `main` would trigger Render's automatic deployment, so production release remains pending the backup/recovery and contractual rate gates in the user's brief.

## GitHub references

Draft review: [PR #23](https://github.com/fcifsdviramgam-lang/H-T-CONTRACT-FOR-FCI/pull/23), branch `fix/partial-master-refresh`.

- `3a820c7` — contract master refresh resilience and five-module frontend regression.
- `7b3923a` — Gandhidham MTF matrix and Item 7 arithmetic tests.
- `b881adb` — configured truck capacity gate and API regression.
- `20e97d7` — this assessment and release boundaries.
