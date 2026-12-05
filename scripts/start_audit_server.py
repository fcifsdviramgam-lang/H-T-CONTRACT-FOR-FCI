"""Start a disposable, loopback-only browser-test application. Never uses production configuration."""
import os
from pathlib import Path
import secrets
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
state = ROOT / 'audit-local'
state.mkdir(exist_ok=True)
password = os.environ.get('HT_E2E_PASSWORD')
if not password:
    raise SystemExit('HT_E2E_PASSWORD is required for this disposable test server.')
temp = tempfile.NamedTemporaryFile(prefix='e2e-', suffix='.db', dir=state, delete=False)
temp.close()
os.environ.update(DATABASE_URL='sqlite:///' + temp.name.replace('\\', '/'), SECRET_KEY=secrets.token_urlsafe(48),
                  DEFAULT_ADMIN_USERNAME='audit-admin', DEFAULT_ADMIN_PASSWORD=password, ENVIRONMENT='testing')
sys.path.insert(0, str(ROOT / 'backend'))
import uvicorn

uvicorn.run('app.main:app', host='127.0.0.1', port=8765, log_level='warning')
