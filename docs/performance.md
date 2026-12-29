# Deep pagination and search

The benchmark uses a PostgreSQL temporary table copied from the jobs schema. It inserts 100,000 generated rows, collects planner statistics and prints EXPLAIN (ANALYZE, BUFFERS) for three queries. The connection rolls the transaction back. The script checks both the configured host and the server address, and requires the local jobpipeline_test database.

From the repository root after the test migration:

```powershell
$env:DB_NAME = "jobpipeline_test"
.\.venv\Scripts\python -m scripts.seed_synthetic
Remove-Item Env:DB_NAME
```

## One local run

| Query | Before indexes | With indexes |
| --- | ---: | ---: |
| Offset 90,000, return 20 | 69.008 ms | 33.753 ms |
| Cursor at the same boundary, return 20 | 31.547 ms | 0.066 ms |
| Search for Python | 37.265 ms | 6.153 ms |

The indexed offset query visited 90,020 index entries. The cursor query started at the requested boundary and visited 20. Full-text search switched from a sequential scan to a bitmap index scan with a heap lookup.

These are single local PostgreSQL 18 execution times with synthetic data. They exclude network, rendering and cursor discovery. The query order and cache state affect the results. A visitor can follow a cursor, but cannot jump to an arbitrary page number.

## Independent reproduction (December 29, 2026)

The same script ran against a disposable local PostgreSQL 18.7 database with
Python 3.15.3 on a Linux cloud computer. This reproduces the pattern from the
earlier run without establishing who ran that earlier benchmark.

| Query | Before indexes | With indexes |
| --- | ---: | ---: |
| Offset 90,000, return 20 | 68.858 ms | 34.787 ms |
| Cursor at the same boundary, return 20 | 34.264 ms | 0.058 ms |
| Search for Python | 34.397 ms | 6.749 ms |

One execution per query, not a median. The database was isolated from Neon and
Render and the synthetic table was rolled back as designed.

## Further checks

Repeat five times and compare medians. Inspect buffer hits and reads in each plan. To measure HTTP response time separately, start the local app and run:

```powershell
Measure-Command { Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/jobs?limit=20' | Out-Null }
Measure-Command { Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/jobs?q=python' | Out-Null }
```
