"""Readiness, SPA and login checks for a CI-only disposable container."""
import json
import os
import time
from urllib.request import Request, urlopen

BASE = 'http://127.0.0.1:8766'
for attempt in range(60):
    try:
        with urlopen(BASE + '/health', timeout=2) as response:
            assert response.status == 200
            assert json.load(response)['status'] == 'ok'
        break
    except Exception:
        if attempt == 59:
            raise
        time.sleep(1)

with urlopen(BASE + '/', timeout=5) as response:
    assert response.status == 200
    assert 'id="root"' in response.read().decode()
request = Request(BASE + '/api/v1/auth/login', data=json.dumps({
    'username': 'container-admin', 'password': os.environ['HT_SMOKE_PASSWORD'],
}).encode(), headers={'Content-Type': 'application/json'}, method='POST')
with urlopen(request, timeout=10) as response:
    assert response.status == 200
    assert json.load(response)['access_token']
print('Disposable Docker/PostgreSQL migrations, database health, SPA and login passed.')
