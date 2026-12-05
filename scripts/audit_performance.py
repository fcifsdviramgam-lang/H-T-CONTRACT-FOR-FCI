"""Bounded synthetic performance probe; explicitly restricted to local PostgreSQL."""
import os
from pathlib import Path
import json
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
import secrets

import psycopg2

ROOT = Path(__file__).resolve().parents[1]
dbname = 'ht_test_perf_' + uuid4().hex[:8]
conn = psycopg2.connect(host='127.0.0.1', port=55432, dbname='postgres', user='audit_user', connect_timeout=3)
try:
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute('CREATE DATABASE ' + dbname)
finally:
    conn.close()
password = secrets.token_urlsafe(24)
os.environ.update(DATABASE_URL=f'postgresql+psycopg2://audit_user@127.0.0.1:55432/{dbname}',
                  ENVIRONMENT='testing', SECRET_KEY=secrets.token_urlsafe(48), DEFAULT_ADMIN_PASSWORD=password,
                  DEFAULT_ADMIN_USERNAME='perf-admin')
sys.path.insert(0, str(ROOT / 'backend'))
from fastapi.testclient import TestClient
from app.main import app

results = []
def timed(call):
    start = time.perf_counter()
    try:
        response = call()
        code = response.status_code
    except Exception:
        code = 599
    return (time.perf_counter() - start) * 1000, code

with TestClient(app) as client:
    login_ms, status = timed(lambda: client.post('/api/v1/auth/login', json={'username': 'perf-admin', 'password': password}))
    assert status == 200
    token = client.post('/api/v1/auth/login', json={'username': 'perf-admin', 'password': password}).json()['access_token']
    headers = {'Authorization': 'Bearer ' + token}
    for users in [5, 10, 25, 50, 100]:
        for endpoint in ['/health', '/api/v1/dashboard/summary', '/api/v1/operations']:
            client.get(endpoint, headers=headers)  # warmed-up sample
            with ThreadPoolExecutor(max_workers=users) as pool:
                samples = list(pool.map(lambda _: timed(lambda: client.get(endpoint, headers=headers)), range(users * 2)))
            elapsed = sorted(t for t, _ in samples)
            results.append({'concurrent_users': users, 'endpoint': endpoint, 'requests': len(samples),
                            'p50_ms': round(statistics.median(elapsed), 2), 'p95_ms': round(elapsed[int(.95 * (len(elapsed) - 1))], 2),
                            'errors': sum(code != 200 for _, code in samples)})
    recovery = client.get('/health')
    assert recovery.status_code == 200

output = {'environment': 'Windows local PostgreSQL 16, synthetic empty dataset, in-process ASGI transport, one account with concurrent request workers',
          'limitations': 'Short bounded concurrency samples. Not a sustained endurance, live-network or populated production benchmark.',
          'login_ms': round(login_ms, 2), 'results': results, 'recovery_after_probe': recovery.status_code}
(ROOT / 'audit-local' / 'performance.json').write_text(json.dumps(output, indent=2), encoding='utf-8')
print(json.dumps(output, indent=2))
