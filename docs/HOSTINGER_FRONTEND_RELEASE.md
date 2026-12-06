# Hostinger frontend release plan

Target requested 6 December 2026: `https://ketan365.store/` (root site). The user chose frontend on Hostinger hPanel and API on Render.

## Verified current state

- `https://ketan365.store/` serves the H&T React page from a Hostinger gateway. Its `/health` reaches a Render/Uvicorn backend and returned `{"status":"ok"}`. `/api/v1/masters/activity-types` returned the expected 401 without authentication.
- The target is **already an active site**, so replacing `public_html` without saving its current files and routing configuration would risk data loss or breaking `/api`.
- Hostinger [framework support](https://www.hostinger.com/support/which-programming-languages-and-frameworks-are-supported-at-hostinger/) and [database support](https://www.hostinger.com/support/which-databases-and-data-tools-are-supported-at-hostinger/) say Web hosting cannot run Python or PostgreSQL. Render must continue to serve the API and database unless a VPS migration is separately planned.
- The feature branch frontend build and 29 tests passed locally. Its new receipt ledger controls are hidden when the API does not expose the ledger endpoint. This keeps the frontend compatible with the older live backend; it does not activate the ledger in production.

## Release procedure

1. Sign in to hPanel and identify the `ketan365.store` website, its document root, and how `/api` and `/health` are forwarded to Render. Record current file hashes and routing rules.
2. Export the site's current files and configuration. Verify that the archive can be opened and contains the current `index.html`, assets, service worker, manifest, and gateway rules. Preserve a known-good rollback copy outside the website root.
3. Fulfil the previously requested production backup and restore gate for the Render PostgreSQL database before changing the production deployment. The free Render database's backup/restore path has not been verified.
4. Upload only the built frontend files to the verified document root, keeping the API gateway and unrelated files intact. Do not upload source code, `.env`, passwords, test data, or PDF attachments.
5. Verify the new `index.html` asset hash, React page, HTTPS, `/health`, authenticated login and contract selection, and that `/api` still reaches Render. Check a deep reload and PWA service worker refresh.
6. If any check fails, restore the saved Hostinger files/configuration and verify the original asset hash and API routing.

The backend migration `0005_bag_transfer_ledger`, awarded rates, and Item 7 workslip integration are **not** part of this frontend-only release. Do not merge the draft PR into `main` merely to publish static assets: that branch has backend changes and Render automatically deploys `main`.
