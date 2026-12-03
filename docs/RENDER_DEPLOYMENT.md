# Render deployment

Deploy `render.yaml` from the repository root. It creates a Docker web service
and PostgreSQL 16 database in Singapore, with an internal database connection
and an HTTP readiness check at `/health`.

Render generates `SECRET_KEY` and `DEFAULT_ADMIN_PASSWORD`. Sign in with the
username `admin` and the generated password from the web service's Environment
page in the Render Dashboard. Change the password after signing in.

The startup command retries database migrations up to five times and exits on
failure. Uvicorn listens on Render's `PORT` and receives shutdown signals.

## Free plan limits

The Blueprint selects free compute for both resources. Free web services spin
down when idle. Free PostgreSQL databases expire after 30 days and have no
backups. Upgrade the database before expiry for continued use.

Uploads are stored on the web service's ephemeral filesystem and can disappear
after a restart or deploy. Persistent attachments require object storage or a
paid service with a persistent disk.

## Verification

Before publishing, run the frontend build and tests, backend tests, and a Docker
build. Validate `render.yaml` with Render's current schema and Blueprint planner.
After deployment, verify `/health`, the login page, and authenticated access.
