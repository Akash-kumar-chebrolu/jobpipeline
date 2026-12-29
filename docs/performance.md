# Deep pagination and search

The benchmark uses a PostgreSQL temporary table copied from the jobs schema. It inserts 100,000 generated rows, collects planner statistics and prints EXPLAIN (ANALYZE, BUFFERS) for three queries. The connection rolls the transaction back. The script checks both the configured host and the server address, and requires the local jobpipeline_test database.

From the repository root after the test migration:

```powershell
$env:DB_NAME = "jobpipeline_test"
.\.venv\Scripts\python -m scripts.seed_synthetic
Remove-Item Env:DB_NAME
```

## Further checks

Repeat five times and compare medians. Inspect buffer hits and reads in each plan. To measure HTTP response time separately, start the local app and run:

```powershell
Measure-Command { Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/jobs?limit=20' | Out-Null }
Measure-Command { Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/jobs?q=python' | Out-Null }
```
