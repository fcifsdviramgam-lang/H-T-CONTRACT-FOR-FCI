# Deployment and backup status

NOT READY FOR PRODUCTION PROMOTION: verified production backup/recovery and governing contract acceptance are outstanding.

Branch: `audit/complete-verification-20261205`. Existing service: `srv-dc8jdju7bikc738nu8b0`. Existing PostgreSQL: `dpg-dc8jdam7bikc738nta80-a`. Previously live commit: `9445b2d`. Previously observed deployment: `dep-dc9g9eivcj2c739s4e7g`. Live URL: https://h-and-t-contract-fci-un0p.onrender.com/

New audit release: NOT DEPLOYED. Production backup/recoverability: BLOCKED. Production records modified by this audit: none. Readiness database query is implemented and locally tested. Startup/migration compatibility was checked locally on PostgreSQL; the revised Docker image remains subject to CI build verification.

No free Render recovery/export exists for this database, external database connections are disabled, and no production dump was supplied. No paid plan was purchased and no external IP allowance or credentials were changed. The database dashboard reported expiry on 2 January 2027.

Do not promote until backup restore, domain acceptance and required CI checks succeed. Keep backups encrypted and outside Git. Confirm rollback compatibility without deleting the new nullable links or restoring test data over production.
