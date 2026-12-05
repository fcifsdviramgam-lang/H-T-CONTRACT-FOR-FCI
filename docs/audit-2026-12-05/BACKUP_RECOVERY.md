# Production backup and isolated recovery gate

No production backup was made during this audit. The existing free Render database disabled exports and external traffic. No upgrade or networking change was made. Do not treat the local migration probe as a production restore.

Use an existing authorized backup or an approved secure database connection. Do not put database credentials, dumps or production records in Git or the test register. A current encrypted logical dump must include all application tables, schema, migration version and sequences. Record the source database identity, UTC snapshot time, PostgreSQL version, encrypted artifact location, size and SHA-256 digest in a private recovery record. Keep the encryption key separately.

Restore only into a new isolated PostgreSQL 16 database, never over production or a database used by another task. Disable application integrations and outbound notifications. Inspect the dump archive before restore, restore with failures stopping the operation, and verify foreign keys and sequences. Compare source-snapshot table counts and selected historical operations, workslip/bill amounts, payment allocations, stock totals, users and audit history. Record differences explicitly. If source-snapshot counts are unavailable, record that limitation rather than comparing a changing live database as if it were the same snapshot.

Apply the proposed migration to a separate restored copy and repeat the comparisons. New nullable movement links must remain empty for historical rows unless individually reconciled against source evidence. Check session revocation, application startup and read-only historical reports. Keep the untouched recovered copy for rollback review.

The release gate requires a recoverable artifact and documented comparison results, governing-contract acceptance and passing CI checks. Promote the exact reviewed commit only after those prerequisites succeed, then verify the Render deployment commit, Live state, `/health`, login and read-only historical reports. Never create dummy production transactions for smoke testing.

Migration 0003 refuses a destructive downgrade. An application rollback requires compatibility review; restoring a backup after new production writes can discard those writes and requires a separate reconciliation decision. No production disaster-recovery exercise or rollback has been verified here.
