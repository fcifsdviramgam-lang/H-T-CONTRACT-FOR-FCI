# Application audit work log

Work branch: `testing/fci-complete-audit`, based on `6e8f333`.

## Release gates

- Production has not been modified by this audit.
- User supplied the 24 April 2025 Gandhidham MTF and confirmed it governs.
- Awarded quote/order/dates, completed financial mapping, official formats and
  a verified production backup location remain pending.
- Production deployment is prohibited until backup and restoration verification.
- All operational, financial, security and destructive tests use disposable local databases.

## Baseline evidence

- 23 backend tests and 3 frontend tests passed; production frontend built.
- Nine new operational/auth regressions failed before their fixes.
- Three static/export security regressions failed before their fixes.
- Nine financial regressions failed before their fixes; two arithmetic controls passed.
- A first repair pass passed 35/36 tests; the remaining test had incorrectly assumed
  new operations start as DRAFT (the existing model starts IN_PROGRESS).
- Isolated PostgreSQL 16 is available in `fci-qa-postgres`, loopback port 55432.
- Raw test logs (synthetic credentials only) stay outside version control in the
  task cache. The final report will contain sanitized results.

## Implemented and verified in local QA

- Empty depot scopes deny access; module permissions enforced on backend.
- Password reset/change invalidates older tokens; temporary password gate enforced.
- Scoped masters/contracts/truck trips/gangs/productivity.
- Static-path containment, PDF markup escaping, Excel formula neutralization.
- Shared rollback/error handling; transaction-scoped operational write protection.
- Explicit source linkage for new physical events, correction synchronization,
  cancellation exclusion, stale-version checks, foreign-reference validation.
- Additive provenance migration. Legacy unlinked physical records are preserved;
  ambiguous historical source corrections require explicit reconciliation.
- Billing unit quantities, percentage-of-SOR mode, distance-specific grouping,
  active count-unit protection, contract/depot/period checks.
- Approved financial source protection, draft workslip refresh, terminal document
  guards and payment-status controls.
- Frontend tooling updated; build/tests and dependency re-audit underway.

## Verification completed

- All 69 PostgreSQL tests pass; SQLite passes 68 with the PostgreSQL-only test
  skipped. All 74 API handler bodies are exercised; statement coverage is about 90%.
- All 14 frontend tests pass. Browser scenario details and final counts are in
  `docs/audit-evidence/browser.json`, including mobile offline saves and refresh.
- Two independent PostgreSQL restores and the migrations preserved hashes for
  121,942 synthetic rows across 37 tables.
- The requested large synthetic dataset was benchmarked before/after fixes.
- Python 3.11/Node 22 container build, startup/migrations, login, access checks,
  frontend and health passed locally. Dependency audits report zero known findings.
- See `AUDIT_REPORT.md` for limitations, findings and official acceptance gaps.

## Remaining release gates

- See `MTF_GANDHIDHAM_REVIEW.md`: published SOR and clauses are reviewed;
  award/order/dates and the remaining contract-specific implementation are pending.
- Await verified production backup location and actual restore verification.
- Review the branch/PR; no merge, production migration or deployment until gates pass.
- Physical device/Safari and printer acceptance remain unexecuted.
