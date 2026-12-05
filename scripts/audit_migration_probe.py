"""Apply the new migration to the previous release's schema on local PostgreSQL."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
import zipfile
import psycopg2

ROOT = Path(__file__).resolve().parents[1]
base = ROOT / 'audit-local' / ('base-' + uuid4().hex[:8])
base.mkdir()
archive = subprocess.check_output(['git', 'archive', '--format=zip', '9445b2d', 'backend'], cwd=ROOT)
with zipfile.ZipFile(io.BytesIO(archive)) as z:
    for item in z.infolist():
        if not (base / item.filename).resolve().is_relative_to(base.resolve()):
            raise RuntimeError('Unexpected archive path')
    z.extractall(base)
database = 'ht_test_migration_' + uuid4().hex[:8]
conn = psycopg2.connect(host='127.0.0.1', port=55432, dbname='postgres', user='audit_user', connect_timeout=3)
conn.autocommit = True
conn.cursor().execute('CREATE DATABASE ' + database)
conn.close()
env = {**os.environ, 'DATABASE_URL': f'postgresql+psycopg2://audit_user@127.0.0.1:55432/{database}', 'ENVIRONMENT': 'testing'}
command = [sys.executable, '-m', 'alembic', 'upgrade', 'head']
subprocess.run(command, cwd=base / 'backend', env=env, check=True, capture_output=True)
conn = psycopg2.connect(host='127.0.0.1', port=55432, dbname=database, user='audit_user', connect_timeout=3)
with conn:
    with conn.cursor() as cur:
        cur.execute("INSERT INTO depots(code,name,is_active,created_at) VALUES ('SYNTHETIC-PRESERVE','Synthetic preservation sentinel',true,now()) RETURNING id,code,name,is_active,created_at")
        sentinel = cur.fetchone()
subprocess.run(command, cwd=ROOT / 'backend', env=env, check=True, capture_output=True)
with conn.cursor() as cur:
    cur.execute('SELECT id,code,name,is_active,created_at FROM depots WHERE code=%s', ('SYNTHETIC-PRESERVE',))
    assert cur.fetchone() == sentinel
    cur.execute("SELECT version_num FROM alembic_version")
    revision = cur.fetchone()[0]
    assert revision == '0003_session_movement'
    cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name='users' AND column_name='session_version'")
    assert cur.fetchone()
    cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name='physical_movements' AND column_name='handling_transaction_id'")
    assert cur.fetchone()
conn.close()
output = {'status': 'PASS', 'database': database, 'from_commit': '9445b2d', 'revision': revision,
          'synthetic_existing_row_preserved': True, 'production_backup_restored': False,
          'limitation': 'Legacy-schema migration and sentinel preservation only. Does not prove recovery of production records.'}
(ROOT / 'audit-local' / 'migration.json').write_text(json.dumps(output, indent=2), encoding='utf-8')
print(json.dumps(output, indent=2))
