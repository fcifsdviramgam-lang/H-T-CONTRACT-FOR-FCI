# Production release verification - 5 December 2026

The tested fixes from PR #21 are deployed and verified. This release record supersedes the deployment-blocked statements in the earlier audit snapshot.

| Item | Verified result |
|---|---|
| Repository | `fcifsdviramgam-lang/H-T-CONTRACT-FOR-FCI` |
| Production branch | `main` |
| Deployed commit | `b77b49cb180ee05729665436bfe6d0ea45c66ece` |
| Render service | `srv-dc8jdju7bikc738nu8b0` |
| Deployment | `dep-dc9s51rm8hqs739h6s40` |
| Render status | `live` |
| Started | 5 December 2026, 1:21:35 PM IST |
| Finished | 5 December 2026, 1:23:02 PM IST |
| Verification | 5 December 2026, 1:24:21 PM IST |
| Live URL | https://h-and-t-contract-fci-un0p.onrender.com/ |

The merged application, Dockerfile and test inputs match the independently verified source commit `8015bc9ea3af98381cfcbf205b14b55c85d6cfd8`. Its [CI run](https://github.com/fcifsdviramgam-lang/H-T-CONTRACT-FOR-FCI/actions/runs/47494835347) passed PostgreSQL tests, dependency scans, frontend tests/build, browser tests, Docker build and isolated PostgreSQL container startup checks. The [post-merge CI run for the exact deployed commit](https://github.com/fcifsdviramgam-lang/H-T-CONTRACT-FOR-FCI/actions/runs/47495971675) also completed successfully, including both backend and frontend jobs and the Docker/PostgreSQL startup checks.

Render did not create an automatic deploy during observation after the merge. A single manual deploy with the build cache cleared was created for the exact merged commit. Its logs confirm migration `0002_dispatch_weight_precision -> 0003_session_movement` and application startup completion. Render subsequently marked that deployment Live.

## Public read-only smoke checks

| Request | Result |
|---|---|
| `/health` | HTTP 200; `{"status":"ok","app":"H&T Contract of FCI","version":"1.0.0"}`; `Cache-Control: no-store` |
| `/` | HTTP 200; React application root present |
| `/assets/index-CbsHUuNd.js` | HTTP 200; 320,231 bytes; updated logout endpoint present |
| `/assets/index-N-9FdSh0.css` | HTTP 200; 17,831 bytes |
| `/sw.js` | HTTP 200; PWA cache version 2 |
| `/api/v1/users` without authentication | HTTP 401 |
| Encoded traversal outside the frontend bundle | HTTP 400; no source content disclosed |

The traversal probe is rejected at the public edge with HTTP 400; the isolated application regression expects HTTP 404. Both reject the request. No operational production data was submitted by these smoke checks. Authenticated production billing and field workflows were not exercised because application credentials were not supplied. Existing sessions require a fresh sign-in after the new session checks take effect; refresh the site before signing in.

Render's error-level application log query returned no entries between Live at 07:53:02 UTC and the check at 07:55:15 UTC. This is a bounded observation, not a guarantee about future traffic or complete authenticated workflow coverage.

## Explicit backup exception and remaining limits

Before this release, the user explicitly selected: "Deploy the tested fixes now without a verified production backup." Deployment proceeded under that exception using the connected GitHub/Render accounts because browser control was unavailable. No database networking settings, credentials, paid plans or resources were changed.

Production backup and isolated restore remain unverified. The free database blocks external connections and disables exports. Its currently reported expiry is 2 January 2027. No approved contractual rates or historical bills were manually changed. The uploaded MTF review does not certify the executed award, awarded percentage, amendments, tax treatment or operational acceptance.

The new migration adds session versions and nullable physical-event links without guessed historical links. No destructive downgrade or production restore was attempted. Application rollback requires compatibility review and must not discard the new schema or newer production writes. The other incomplete checks remain documented in the original audit register.
