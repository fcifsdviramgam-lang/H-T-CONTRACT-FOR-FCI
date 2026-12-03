# Automated Testing Report — H&T Contract of FCI

## Test Environment
- **Backend Test Runner**: `pytest 9.2.0` (Python 3.11.2, isolated SQLite test DB with full SQLAlchemy 2.0 ORM constraints & foreign keys enabled).
- **Frontend Test Runner**: `Vitest 2.1.9` + TypeScript `tsc --noEmit` + Vite `5.4.21` production build.
- **Sample Data Policy**: All test fixtures live strictly inside `backend/tests/conftest.py` using an ephemeral temporary database; zero sample transactions or hardcoded FCI rates exist in production code.

## Mandatory Functional Test Cases (8/8 PASSED)
| # | Test Case | Automated Test Function | Verified Result | Status |
|---|---|---|---|---|
| 1 | Direct wagon-to-truck receipt (W001: 1000 bags -> T001 400, T002 350, T003 250) | `test_case_1_direct_wagon_to_truck_receipt` | Wagon unloaded = 1000, Truck loaded = 1000, Balance = 0, Physical receipt = 1000, Discrepancy = 0 | PASSED |
| 2 | Multiple gangs on one wagon (W002: G001 600, G002 400) | `test_case_2_multiple_gangs_one_wagon` | Handled = 1000, Balance = 0, Productivity G001 = 600, G002 = 400 | PASSED |
| 3 | Multiple handling activities (500 bags x 4 stages) | `test_case_3_multiple_handling_activities_physical_vs_handling` | Physical quantity = 500 bags (NOT 2000), Activity volume = 2000 bag-handlings | PASSED |
| 4 | Railway issue (T001 400 + T002 350 + T003 250 -> W003) | `test_case_4_railway_issue_multiple_trucks_one_wagon` | Wagon loaded = 1000, Physical issue = 1000, 3 truck trips & 3 individual gang allocations recorded | PASSED |
| 5 | Duplicate workslip prevention | `test_case_5_and_6_duplicate_workslip_and_bill_calculation` | Second workslip for same transaction rejected with HTTP `409 Conflict` | PASSED |
| 6 | Bill calculation (illustrative test rate ₹250/100 bags x 2000 bags) | `test_case_5_and_6_duplicate_workslip_and_bill_calculation` | Exact Decimal gross & net amount = `₹5000.00`; duplicate bill on same workslip blocked | PASSED |
| 7 | Correction of approved entry by Field User | `test_case_7_correction_of_approved_entry` | Field User edit blocked (`403`); Admin authorized correction succeeds, preserves original snapshot (`500`) & logs revision history | PASSED |
| 8 | Concurrent field users updating same wagon | `test_case_8_concurrent_field_users_optimistic_locking` | Optimistic lock (`expected_version`) allows v1->v2, rejects stale v1 with HTTP `409 Conflict`, succeeds after refresh | PASSED |

## Additional Security, Export, AI & Frontend Tests
- `test_rbac_field_user_restrictions`: **PASSED** (403 on Users, Audit, Workslips, Bills, Contract Rates, AI).
- `test_login_rate_limiting`: **PASSED** (HTTP 429 triggered after 5 failed attempts).
- `test_idempotency_prevents_double_click_duplicates`: **PASSED** (duplicate submission returns original record without double-counting).
- `test_dashboard_reports_pdf_excel_and_ai`: **PASSED** (A4 PDF `%PDF` verified, Excel `.xlsx` verified, Dashboard KPIs verified, Read-Only AI assistant verified, `/health` verified).
- Frontend Vitest (`src/__tests__/offlineQueue.test.ts`): **3/3 PASSED** (EN/Hindi i18n + offline idempotent queue).
- Frontend `tsc --noEmit && vite build`: **PASSED** (0 TypeScript errors, production bundle generated cleanly).
