# Deployment and backup status

**Release update:** commit `b77b49c` is now Live and publicly verified. The user explicitly authorized deployment without a verified production backup. See [the current release verification](RELEASE_VERIFICATION.md). The following text is the pre-deployment audit snapshot and records the conditions before that exception.

NOT READY FOR PRODUCTION PROMOTION: verified production backup/recovery and governing contract acceptance are outstanding.

Branch: `audit/complete-verification-20261205`. Existing service: `srv-dc8jdju7bikc738nu8b0`. Existing PostgreSQL: `dpg-dc8jdam7bikc738nta80-a`. Previously live commit: `9445b2d`. Previously observed deployment: `dep-dc9g9eivcj2c739s4e7g`. Live URL: https://h-and-t-contract-fci-un0p.onrender.com/

New audit release: NOT DEPLOYED. Production backup/recoverability: BLOCKED. Production records modified by this audit: none. Readiness database query is implemented and locally tested. Startup/migration compatibility was checked locally on PostgreSQL; the revised image build and isolated PostgreSQL container startup, migrations, health, SPA and login checks passed in CI.

No free Render recovery/export exists for this database, external database connections are disabled, and no production dump was supplied. No paid plan was purchased and no external IP allowance or credentials were changed. The database dashboard reported expiry on 2 January 2027.

Do not promote until backup restore, domain acceptance and required CI checks succeed. Keep backups encrypted and outside Git. Confirm rollback compatibility without deleting the new nullable links or restoring test data over production.

Independent CI verification: {"application_commit": "8015bc9ea3af98381cfcbf205b14b55c85d6cfd8", "workflow_run_id": 47494835347, "url": "https://github.com/fcifsdviramgam-lang/H-T-CONTRACT-FOR-FCI/actions/runs/47494835347", "backend_job_id": 145595483209, "frontend_job_id": 145595482860, "backend_job": "success", "frontend_job": "success", "postgresql_tests_passed": 140, "postgresql_tests_skipped": 1, "frontend_tests_passed": 28, "browser_tests_passed": 11, "python_dependency_scan": "passed", "npm_dependency_scan": "passed", "docker_build_passed": true, "docker_runtime_passed": true, "container_checks": ["PostgreSQL migrations", "database readiness", "SPA", "login"], "production_deployed": false}

Public health recheck: 2026-12-05T07:30:23.9422041Z; HTTP 200; `{"status":"ok","app":"H&T Contract of FCI","version":"1.0.0"}`. Existing browser-observed deploy started 4 December 2026 at 11:51:46 PM IST and completed at about 11:52:50 PM IST. The audit branch was not deployed.
