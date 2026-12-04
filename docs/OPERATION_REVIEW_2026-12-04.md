# Operation logic review — 4 December 2026

The application manages FCI contractor handling work from movement creation through stock reconciliation, workslips and payment. This review keeps the agreed operating model: administrators create movements; field users carry out work in their assigned depots with their enabled work functions.

```mermaid
flowchart TD
    A[Administrator configures Masters and contract] --> B[Administrator creates Receipt or daily Issue]
    B --> C[User allots gang, wagon or truck, and planned bags]
    C --> D[User records actual completed work]
    C --> E[Cancel unused allotment with reason]
    D --> F[Handling transaction]
    F --> G[Physical stock only at the movement boundary]
    F --> H[Reconcile and administrator verifies]
    G --> H
    E --> H
    H --> I[Workslip from eligible verified work]
    I --> J[Approved workslip to contractor bill]
    J --> K[Recorded payments determine paid status]
```

## Changes from verified findings

| Finding | Resulting behavior |
|---|---|
| Operations could be approved while gangs or truck trips remained active. Unused planned work had no clear cancellation control. | Submission, verification, approval and locking require all active allotments/trips to finish. Receipt and Issue show pending work. Users can cancel unused allotments with a recorded reason; this does not post stock. Recorded actual work requires correction instead. |
| Generic write routes did not consistently enforce the enabled work module or selected resource's contractor/depot. | Receipt/Issue writes require that function; trip writes require Truck access. Selected gangs, trucks, godowns and activity categories are checked against the movement. Transport users can still read operation references. |
| Editing a physical handling transaction could leave its separately recorded stock quantity unchanged. A zero total could leave stale wagon quantities. | New physical entries have a unique link to their handling transaction. Quantity corrections update handling, physical stock, wagon and operation totals together, including zero. Internal handling corrections leave stock unchanged. Original and corrected values are audited. |
| Historical physical and handling records have no direct link. Repeated equal-sized loads cannot safely be identified by row order. | The migration adds a nullable link without rewriting quantities or guessing historical matches. Old records link automatically only when both sides match uniquely. Otherwise the administrator must reconcile and explicitly select the matching stock entry in the correction form. |
| A network failure could generate a different retry key; drafts were not partitioned by account. | Quick handling keeps its original request key through retries. Offline drafts and last selections belong to their original account. HTTP validation failures remain errors. Unknown older drafts are preserved for administrator assignment to the original owner; assignment makes no server write. |
| A Master-data fetch failure could clear a valid saved login. | Valid sessions stay signed in with a Refresh access message. Temporary session-check failures offer retry; an explicit server 401 clears the expired token. |
| Paid status could be set manually without a payment; payment retries could duplicate entries; cancelled financial records could reopen. | Payment records determine paid status. Same-reference identical payment retries return the saved result, while changed details conflict. Bills with payments cannot release their workslips through status changes. Cancelled bills/workslips remain cancelled. Bill generation checks depot and date-period order. |
| Cancelled trips contributed to wagon transported quantities and inactive resources could be marked available after work completion. | Cancelled trips are excluded from transported totals. Gang release preserves inactive status; truck availability considers remaining active trips. Trip updates reject negative weights, gross below tare, and locked-operation changes, and are audited. |

## Validation and release notes

- The complete 106-test backend suite passed. Final focused stock, migration, payment and workflow checks pass, including one additional resource-scope regression (107 backend tests in total across the runs).
- All 37 frontend tests pass, including field work access, daily Issue allotment/cancellation, explicit stock correction, account-isolated retries and session recovery. The production frontend build passes.
- Migration tests exercise fresh and historical schemas, repeated upgrade, unique links, foreign-key deletion behavior and downgrade while preserving quantities.
- No test work, stock entries, payments, rates or accounts were written to the live application.
- Deployment must run `alembic upgrade head` before serving this version, as the normal container startup does. Migration `0003_physical_handling_link` adds a nullable foreign key and unique index; it does not reconcile historical figures. Follow the existing backup procedure before production schema changes.

This is a focused application-integrity review. Contract rates, tender activity eligibility, GST/TDS rules, financial refund/reversal procedures and actual depot balances were not changed or certified. SQLite regression tests do not establish production PostgreSQL concurrency behavior under a full shift. A supervisor should reconcile an actual receipt, issue and signed workslip/bill sample through the normal acceptance process. Complete trip timestamps/document capture and a dedicated failed-offline-draft editor remain useful future usability work.
