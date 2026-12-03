# Known Limitations & Deployment Status

## 1. Deployment Status
- **Build & Automated Verification**: Complete and verified in the local development sandbox (Backend `pytest` 11/11 passed, Frontend `vitest` 3/3 passed, `tsc --noEmit` & `vite build` passed, live FastAPI + built SPA smoke test passed).
- **Cloud Hosting Status**: Ready for one-click deployment to **Render** via `render.yaml` (free-tier Docker Web Service + PostgreSQL 16 database) or any Docker host via `docker-compose.yml`. Because no GitHub credentials or paid cloud tokens were accessed from this sandbox, live cloud deployment is completed by pushing this repository to GitHub and connecting it to Render as a Blueprint.

## 2. Configurable FCI Contractual Rules (Documents Needed Before Live Billing)
Per FCI governance requirements, no tender rates or MTF conditions are hardcoded. Before generating live contractor bills, the Administrator should configure the following from the actual awarded **FCI Model Tender Form (MTF)**, **Schedule of Rates (SOR)**, and **Work Order**:
1. Exact activity-wise SOR base rates, awarded % above/below SOR, and effective dates.
2. Exact composite vs. individual activity billability rules (e.g., whether Pilling/De-pilling or Wafery are separately payable under the specific depot contract).
3. Applicable GST rate, TDS section rate (e.g., 194C), security deposit deduction %, and contract-specific rounding rules.
4. Any custom regional annexure layout required by the Area Office / Regional Office for Workslip and Bill printouts.

## 3. Known Technical Limitations & Recommended Next Enhancements
1. **In-Memory Login Rate Limiter**: Works cleanly for single-instance Render deployments; for multi-replica horizontal scaling, swap `_login_attempts` in `backend/app/security.py` to Redis.
2. **Offline Sync Storage**: Currently uses `localStorage` with unique `idempotency_key` deduplication for offline handling entries. For heavy multi-day offline usage with large photo attachments, upgrading to IndexedDB background sync is recommended.
3. **AI Operational Assistant**: Implemented as a deterministic, zero-hallucination, read-only SQL/ORM query engine so the app works with zero paid LLM API costs and remains 100% available offline/without external AI keys. Natural-language query phrasing outside the built-in operational intents can be extended by plugging in an optional LLM text-to-intent layer behind the same read-only query functions.
4. **File Attachment Storage**: Local disk (`UPLOAD_DIR`) is ephemeral on Render's free tier; for persistent supporting photographs/scanned RR copies in production, mount a persistent disk or connect S3/Cloudflare R2.
