# Performance testing

Windows local PostgreSQL 16, synthetic empty dataset, in-process ASGI transport, one account with concurrent request workers.

Short bounded concurrency samples. Not a sustained endurance, live-network or populated production benchmark.

Before correction, the probe terminated with SQLAlchemy QueuePool exhaustion (5 base connections, 10 overflow, 30-second timeout). After an asynchronous request gate held through dependency cleanup, the same bounded probe returned no errors. No before-change p95 was recorded, so none is invented.

| Concurrent request workers | Endpoint | Samples | p50 ms | p95 ms | Errors |
|---|---|---|---|---|---|
| 5 | /health | 10 | 7.24 | 61.68 | 0 |
| 5 | /api/v1/dashboard/summary | 10 | 56.36 | 72.71 | 0 |
| 5 | /api/v1/operations | 10 | 21.68 | 22.8 | 0 |
| 10 | /health | 20 | 25.72 | 71.87 | 0 |
| 10 | /api/v1/dashboard/summary | 20 | 144.78 | 248.83 | 0 |
| 10 | /api/v1/operations | 20 | 42.8 | 119.61 | 0 |
| 25 | /health | 50 | 89.89 | 127.81 | 0 |
| 25 | /api/v1/dashboard/summary | 50 | 331.06 | 440.54 | 0 |
| 25 | /api/v1/operations | 50 | 138.59 | 211.89 | 0 |
| 50 | /health | 100 | 140.59 | 167.08 | 0 |
| 50 | /api/v1/dashboard/summary | 100 | 629.85 | 710.75 | 0 |
| 50 | /api/v1/operations | 100 | 265.45 | 346.42 | 0 |
| 100 | /health | 200 | 263.39 | 315.16 | 0 |
| 100 | /api/v1/dashboard/summary | 200 | 1322.59 | 1493.33 | 0 |
| 100 | /api/v1/operations | 200 | 446.6 | 565.3 | 0 |

Measured login: 194.4 ms. Recovery health response: HTTP 200. These are workers sharing one synthetic account, not 100 separately provisioned users. No production network, realistic large dataset, endurance, CPU/memory-leak or free Render capacity guarantee is inferred. The 100-worker dashboard p95 exceeds the proposed one-second API target.
