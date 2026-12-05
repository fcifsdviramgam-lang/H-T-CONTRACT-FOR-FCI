# Receipt operation expiry date

Administrators can enter an **Expiry date (optional)** in **Receipt Operation > Create Receipt Operation**. Save the operation normally or create it with a dispatch sheet. The selected date is shown in the Receipt list and under **View operation details**, including after refreshing the page.

The date is for reference only. It does not prevent entries or automatically lock the operation after expiry. It does not extend or modify the selected contract or its approved rates. Leave it blank when no expiry is needed. A date before the operation date is rejected.

Migration `0004_operation_expiry` adds a nullable date column to `operations`. Existing operations retain a blank expiry and their other values are preserved. Administrators remain the only users who can create operations; assigned field users can see the saved expiry.

Verification covers both ordinary creation and dispatch-sheet creation, database persistence, assigned-user visibility, optional dates, invalid date ordering and recording work after expiry. The browser regression creates a Receipt with an expiry, refreshes the application and verifies the date in its saved details. A separate local PostgreSQL upgrade probe preserved an existing synthetic operation from the previous release.

## Release verification

Released through [PR #22](https://github.com/fcifsdviramgam-lang/H-T-CONTRACT-FOR-FCI/pull/22) as commit `e18728ab30f446164fff43e7122aae80fc1a4603`. [CI](https://github.com/fcifsdviramgam-lang/H-T-CONTRACT-FOR-FCI/actions/runs/47517125322) passed 143 PostgreSQL tests (one OCR skip), 28 frontend tests, all 11 browser checks, dependency scans and Docker/PostgreSQL startup checks. The merged application files match the CI-verified source.

Render deployment `dep-dc9vs3qvcj2c73d15t4g` reached Live on 5 December 2026 at 5:37:04 PM IST. Logs confirm migration `0003_session_movement -> 0004_operation_expiry` and application startup completion. Public checks at 5:37:43 PM IST returned HTTP 200 with `status: ok`, confirmed the optional date in the API schema and found the new label in the published JavaScript bundle. No production operational records were created for testing. Browser creation/refresh tests used a disposable database; authenticated production creation was not performed.

The existing production-backup verification limit remains unchanged. No contract rate, historical bill or database networking setting was changed for this feature.
