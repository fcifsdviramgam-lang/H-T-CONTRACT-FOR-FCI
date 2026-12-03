# Release and rollback — audit branch

## Current hold

The user requires a verified production backup before database changes and
deployment. The Gandhidham MTF has now been supplied and confirmed as governing;
see `MTF_GANDHIDHAM_REVIEW.md`. Award details, remaining financial mapping and
the verified production backup/restore evidence are still pending.
Do not merge this branch into auto-deploying `main`, trigger a Render
deployment or run migrations against production while these gates remain open.

Production: https://h-and-t-contract-fci-un0p.onrender.com
Render service: `srv-dc8jdju7bikc738nu8b0` in the confirmed workspace
`tea-dblh55rncjis73drm9vg`. Baseline code: `6e8f333`.

## Before release

1. Use the reviewed Gandhidham MTF; obtain the accepted price bid/order,
   amendments and actual
   workslip/bill formats. Reconcile activity mappings, percentage modes,
   quantities, GST/TDS, deductions, approvals and layouts. Record any changes
   and rerun affected tests. Do not substitute illustrative test rates.
2. Inspect the user-provided production backup privately. Record its timestamp,
   PostgreSQL version, integrity checksum and secure retention location. Verify
   that it represents the intended production database and includes all data,
   schema and required ownership/extension information.
3. Restore that backup into a **new isolated database**. Confirm row counts and
   representative operational, financial, audit and relationship checks. A
   backup file existing or `pg_restore --list` succeeding is insufficient proof
   of restoration. Never restore over the live database to test a backup.
4. Check for duplicate active bill/workslip links and duplicate payment
   references. Investigate against source records; do not auto-delete or merge
   history to make an index apply. Rehearse the migrations on the restored copy.
5. Review historical unlinked physical events. The migration does not infer
   provenance. Have an authorized person review any required mapping; keep
   ambiguous corrections blocked. Confirm no operational data was lost in the
   restored-copy migration.
6. Preserve current service configuration and immutable release reference
   privately. Check the free Postgres expiry/retention and available capacity.
   Do not expose secrets in Git, reports, terminal output or screenshots.
7. Review all tests, build evidence and this report. Check permissions,
   `DATABASE_URL`, stable `SECRET_KEY`, existing administrator credentials,
   configured CORS and `/health`. Existing sessions will need to sign in again.

## Deploy after the gates pass

Use the existing service and approved workspace, with the reviewed commit and
no paid resources. The Docker entrypoint runs `alembic upgrade head` before
starting Uvicorn on `$PORT`. Failed migrations stop startup after bounded
retries. They must not be bypassed by recreating tables or resetting data.

Prevent concurrent application writes during a reviewed production migration
and backup cutover as appropriate to the existing service. Verify Render logs,
migration head, startup, health and frontend assets. Check administrator and
field logins/permissions using authorized accounts. Keep synthetic operational
and payment tests out of production; compare pre/post historical counts and
financial/audit samples without altering their contents. Confirm the selected
deployment commit, not only a successful health response.

## Rollback

1. Halt further release writes if a serious integrity problem is observed;
   retain logs and the failing commit. Do not erase current records.
2. An application-code rollback may be compatible with the additive schema,
   but older code lacks the new integrity guards. Review that risk and use a
   controlled read-only state before allowing old writers.
3. If data restoration is required, restore the verified pre-release backup
   into a separate database. Compare all writes since the backup and obtain
   an authorized reconciliation/cutover decision. Preserve the current database
   and its audit trail; do not overwrite or delete them.
4. Change service configuration only to the reviewed database/release and
   validate health, permissions and historical samples. Record the result and
   any reconciled post-backup transactions.

Never use `alembic downgrade base`: the original initial migration drops the
schema. Migration `0002` deliberately refuses a destructive provenance
downgrade. The local synthetic restore rehearsal demonstrates the procedure;
it is not evidence that the production backup is verified.
