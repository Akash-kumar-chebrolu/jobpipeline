# JobPipeline

[![JobPipeline CI](https://github.com/Akash-kumar-chebrolu/jobpipeline/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Akash-kumar-chebrolu/jobpipeline/actions/workflows/ci.yml)

JobPipeline is a Python job board in development. The current build exposes health checks and includes a PostgreSQL schema for companies, job sources, listings and import history.

[Live API docs](https://jobpipeline-rrpj.onrender.com/docs) | [Health](https://jobpipeline-rrpj.onrender.com/health) | [Database health](https://jobpipeline-rrpj.onrender.com/health/db)

The first load can take up to a minute on the free tier.

## How it works

```text
GET /           -> redirect to /docs
GET /health     -> FastAPI process check
GET /health/db  -> SQLAlchemy async engine -> PostgreSQL SELECT 1
Alembic         -> companies, job_sources, jobs, ingest_runs, raw_payloads
```

The database probe checks connectivity. It does not check schema permissions or whether listings exist.

## Database schema

The migration seeds Remotive and Arbeitnow. A source ID and external job ID identify each listing. PostgreSQL indexes the title and description for full-text search, tags for filtering, and active listings by publication time and ID. Import runs track outcomes, while raw snapshots are unique per source, listing and payload hash.

Revision `ba33ada92e13` expects empty baseline tables. If they already contain data, prepare a backfill before upgrading. The rollback removes seeded sources and is intended for an unused database.

## Feed adapters

The adapters convert source-specific fields into immutable raw job records. The records still contain untrusted HTML and source timestamps. They are not ready to render or store.

| Source | Coverage | Retry delays |
| --- | --- | --- |
| [Remotive](https://remotive.com/) | Full feed | 30 seconds, once |
| [Arbeitnow](https://www.arbeitnow.com/) | Pages 1 and 2, one second apart | 1, 2 and 4 seconds with up to 30% jitter |

Only timeouts, connection failures and 5xx responses trigger retries. A missing list or failed second page fails the fetch. Offline tests use synthetic JSON under `tests/data/` and HTTPX MockTransport. Run them with `.\.venv\Scripts\python -m pytest tests/unit -q`. Keep real downloads under the ignored `practice/` directory.

## Local setup

Use Python 3.15, uv and PostgreSQL 18. Provision two local databases named jobpipeline_dev and jobpipeline_test owned by jobpipeline_migrator, plus a restricted jobpipeline_app login. Run the following from the repository root in PowerShell.

```powershell
uv venv --python 3.15
uv pip install -r requirements-dev.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python -m alembic upgrade head
psql -h 127.0.0.1 -U jobpipeline_migrator -d jobpipeline_dev -v app_role=jobpipeline_app -f scripts/grant_app_role.sql
.\.venv\Scripts\python -m uvicorn jobpipeline.main:app --reload
```

After copying the template, set the local app password in .env. For Alembic only, supply DB_MIGRATION_USER and DB_MIGRATION_PASSWORD through the process environment. Keep owner credentials out of the running web service. Open [local docs](http://127.0.0.1:8000/docs).

## Tests

Prepare the test database once using the migration owner credentials as above. The test guard only permits localhost or 127.0.0.1 and selects jobpipeline_test before importing the application.

```powershell
$env:DB_NAME = "jobpipeline_test"
.\.venv\Scripts\python -m alembic upgrade head
psql -h 127.0.0.1 -U jobpipeline_migrator -d jobpipeline_test -v app_role=jobpipeline_app -f scripts/grant_app_role.sql
Remove-Item Env:DB_NAME
.\.venv\Scripts\ruff check .
.\.venv\Scripts\python -m pytest -q
```

## Ingestion exercises and maintenance

The company key exercise is separate from the default test suite. Implement `normalize_company_key` in `jobpipeline/ingest/normalize.py` and run the following five cases. They currently raise `NotImplementedError`.

```powershell
.\.venv\Scripts\python -m pytest tests/unit/company_key_exercise.py -q
```

### Offline ingestion

The CLI records attempts, validates files and rolls back failed imports. **Valid listings cannot be stored yet.** The company key above and the jobs upsert in `jobpipeline/repositories/jobs.py` are author exercises. The two repeat-import tests report skips until these steps are implemented. Run them against the local test database with:

```powershell
.\.venv\Scripts\python -m pytest tests/test_ingest.py -q -rs
```

After completing the exercises, use a local development database for these imports. The Remotive fixture contains one deliberately invalid listing, so expect a partial run. File mode bypasses HTTP and the six-hour interval and is unavailable in production.

```powershell
.\.venv\Scripts\python -m jobpipeline.ingest --source remotive --from-file tests/data/remotive_sample.json
.\.venv\Scripts\python -m jobpipeline.ingest --source arbeitnow --from-file tests/data/arbeitnow_page1.json
```

For the upsert, return a mapping from changed external IDs to insertion flags. Preserve first-seen and creation times. The runner refreshes unchanged records separately. Verify a salary change updates one row without increasing the listing count, then check for duplicate source and external-ID pairs.

### Retention

The maintenance command (`python -m jobpipeline.maintenance`) modifies the configured database. It deactivates Arbeitnow jobs unseen for over 14 days, deletes raw snapshots older than 30 days and deletes inactive jobs unseen for over 60 days. The automated test rolls these operations back.

## Sources and next steps

Remotive and Arbeitnow provide the source formats. The adapters are tested offline. The normalizer validates listing fields, converts dates to UTC, filters HTML and computes stable content hashes. The company lookup key and ingestion writes are pending. Scheduled imports, search and listing pages are pending.

## How this was built

The project started with FastAPI health endpoints and a hand-defined SQLAlchemy model. Codex assisted with the package restructure and database setup. See [engineering decisions](docs/decisions.md) and [AI use](docs/ai-use.md).
