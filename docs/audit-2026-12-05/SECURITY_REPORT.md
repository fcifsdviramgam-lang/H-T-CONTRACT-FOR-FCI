# Security audit

Targeted source review, adversarial regression tests, npm audit, pip-audit and Bandit were executed against local source/test environments. No disruptive production penetration testing was performed.

Final npm and Python advisory scans found zero known vulnerabilities in the installed dependency sets at scan time. This is not a guarantee of absence of vulnerabilities or a full ASVS certification.

Bandit emitted six findings: two LOW hardcoded-password heuristics for the protocol word `bearer`; one MEDIUM SQL-string heuristic for a non-SQL idempotency key in `receipt_work.py`; and three LOW notices about local OCR subprocess usage. The OCR invocation uses a fixed executable/argument list, normalized image input over stdin, no shell, size/pixel limits, timeout and bounded execution. These findings were reviewed rather than hidden.

| ID | Severity | Cause | Correction | Files | Verification |
|---|---|---|---|---|---|
| D01 | P0 | Password reset/change did not revoke existing tokens | Password-bound JWT fingerprint, session version and replacement token | security.py; routers/auth.py; routers/users.py | password_reset_revokes; password_change_revokes; logout_and_suspension |
| D02 | P1 | Temporary-password restriction existed only in the frontend | Backend gate and working first-login UI | security.py; App.tsx | temporary_password_cannot; field user changes temporary |
| D03 | P0 | Generic work APIs bypassed module permissions; contractor data was broadly exposed | Check operation module and contractor/depot scope | security.py; routers/operations.py; routers/contracts.py; routers/labour.py; routers/trucks.py | module_permission_enforced; field_views_follow_depot |
| D14 | P0 | Offline retries could receive a different idempotency key or be sent by another user | Create the key before sending and preserve it; isolate owned drafts | services/api.ts; services/offlineQueue.ts; App.tsx | original key; isolates drafts |
| D15 | P1 | Excel export treated untrusted text as formulas | Neutralize spreadsheet formula prefixes in all text fields | services/exports.py | export_neutralizes_untrusted |
| D18 | P1 | Dependency scans reported six frontend packages and two Python advisories | Update compatible build/test tools and telemetry 1.45.2 | frontend/package*.json; backend/requirements.txt | npm-audit-final.json; python-audit-final.json |
| D22 | P1 | Static fallback did not enforce that files remain under frontend/dist | Resolve and enforce the bundle directory boundary | main.py | static fallback rejects paths |
| D24 | P1 | Forged forwarding headers and parallel checks could bypass the login limiter | Use server-resolved client address, atomic reservations and bounded buckets | security.py; routers/auth.py | forged_forwarded_headers |
| D26 | P1 | The Linux runner inherited setuptools 79.0.1 with known advisories | Upgrade setuptools to at least 84.1.0 in CI and the application Docker image | Dockerfile; .github/workflows/verify.yml | CI pip-audit and Docker checks |

The first independent Linux scan also found three advisory entries affecting the runner's setuptools 79.0.1. CI and the Docker image now upgrade setuptools to at least 84.1.0. CI results record whether the corrected scan/build completed.

Temporary password and existing-token bypasses are closed. Logout revokes all sessions for that account. Revocation is durable in the database. The login limiter is process-local; cross-instance/shared rate limiting remains outside the verified single-service deployment. User-owned offline drafts are retained across sign-out. Legacy drafts without a verifiable owner are not automatically replayed. JWT storage remains in browser localStorage; full XSS/accessibility/ASVS assurance is not claimed.
