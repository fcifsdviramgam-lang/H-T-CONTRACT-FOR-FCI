# Administrator Setup Guide — H&T Contract of FCI

## 1. Initial Bootstrap & Login
1. Set environment variables (`.env` or Render Dashboard):
   - `DATABASE_URL`: PostgreSQL 16 connection string.
   - `SECRET_KEY`: Random 64-character hex/base64 string.
   - `DEFAULT_ADMIN_USERNAME` and `DEFAULT_ADMIN_PASSWORD`: Initial Administrator credentials.
2. On first startup, `alembic upgrade head` creates all 37 relational tables and `bootstrap_system()` seeds roles (`ADMIN`, `FIELD_USER`), module permissions, and standard FCI handling activity types.
3. Sign in with the Administrator account and immediately change the password via **Change Password**.

## 2. Master Data Configuration (**Settings & Masters**)
Before field users begin operations, configure:
1. **Depots** (e.g., FSD Depot Code, Name, District, State) and **Godowns** inside each depot.
2. **Railway Sidings / Goods Sheds** linked to stations/depots.
3. **Commodities** (Wheat, Rice, Paddy, etc.) with default bag weight (e.g., `50.000` kg).
4. **Contractors** (Code, Legal Name, GSTIN, PAN, Contact details).

## 3. Contract & Rate Schedule Setup (**Contracts & Rates**)
- No FCI contractual rates or MTF tender conditions are hardcoded.
- Create each active **Contract** (Contract Number, Contractor, Depot/Siding, Commencement & Expiry Dates, default GST %, TDS %, and Rounding Rule: `NEAREST_PAISA`, `NEAREST_RUPEE`, or `FLOOR_RUPEE`).
- Add **Contract Rates** per activity type, choosing the exact contractual unit (`PER_BAG`, `PER_100_BAGS`, `PER_1000_BAGS`, `PER_QUINTAL`, `PER_MT`, `PER_TRUCK`, `PER_TRIP`, `PER_MT_KM`, `PER_WAGON`, or `CUSTOM`) and mode (`FIXED` or `SOR_PERCENT` +/- % above/below Schedule of Rates).
- Use **Revise Rate** for contract amendments; historical effective dates are preserved so past bills retain their original transaction-date rates.
- Mark `is_billable = true` only for activities separately payable under the applicable MTF/Contract, and keep `allow_with_composite = false` to block double billing of composite activities (e.g., Direct Wagon-to-Truck) alongside sub-activities.

## 4. Field User Provisioning (**User Management**)
- Create Field User accounts with temporary passwords, assigned Depot/Siding locations, and module permissions (`dashboard`, `receipt`, `issue`, `labour`, `truck`).
- Under **User Management**, select each field user's **User work functions** when creating the account. For existing accounts, select **Edit work access**, choose assigned depots and Receipt/Issue/Labour/Truck functions, then **Save work access**. The user can select **Refresh access** to apply the updated functions and reload operation lists without signing out. A user with no work functions enabled sees an explanatory message.
- Create Receipt movements and daily Issue operations before field users start work. Only administrators can create movements, including creation from a dispatch-sheet upload. For Receipt, enter the contract, depot, commodity and receipt details; optionally preview the dispatch workbook and select **Create Receipt with Dispatch Sheet**. For Issue, choose the date, contract, depot and commodity and select **Create / Open Daily Issue**; the same combination reopens the existing operation.
- Field users select your operations in their assigned depots and record gang/truck assignments, handling and actual loaded bags. Creation controls and creation APIs are administrator-only. Existing field-created movements are preserved for administrator access.
- Suspend/deactivate users or reset passwords anytime; every change is logged in the immutable **Audit Trail**.

## 5. Verification, Workslips & Contractor Billing
1. Review submitted operations and transactions; **Verify & Approve** or **Return for Correction**.
2. To correct an already-approved transaction, use **Authorized Correction** with a mandatory written reason — the original snapshot is preserved in `handling_transaction_revisions`.
3. Generate **Workslips** from verified/approved transactions (duplicate inclusion is blocked at DB + service layers). Approve & Lock workslips, then download A4 PDF or Excel.
4. Generate **Contractor Bills** from approved unbilled workslips, verify GST/TDS/recoveries/penalties, record payments, and export A4 PDF/Excel.

## 6. Database Backup & Restore (PostgreSQL)
```bash
# Backup
pg_dump "$DATABASE_URL" --format=custom --file="fci_ht_backup_$(date +%Y%m%d).dump"

# Restore
pg_restore --clean --if-exists --dbname="$DATABASE_URL" fci_ht_backup_YYYYMMDD.dump
```
