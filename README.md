# JobPipeline

[![JobPipeline CI](https://github.com/Akash-kumar-chebrolu/jobpipeline/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Akash-kumar-chebrolu/jobpipeline/actions/workflows/ci.yml)

JobPipeline is a searchable job board built with FastAPI and PostgreSQL. It imports listings from Remotive and Arbeitnow, tracks changes and links each result to its original post.

[Browse jobs](https://jobpipeline-rrpj.onrender.com/) | [API docs](https://jobpipeline-rrpj.onrender.com/docs) | [Health](https://jobpipeline-rrpj.onrender.com/health) | [Database health](https://jobpipeline-rrpj.onrender.com/health/db)

The first load can take up to a minute on the free tier.

## How it works

```text
GET / and /api/v1/jobs -> shared search -> PostgreSQL
GET /health     -> FastAPI process check
GET /health/db  -> SQLAlchemy async engine -> PostgreSQL SELECT 1
Feed or JSON file -> adapter -> validation and sanitization -> PostgreSQL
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

Use Python 3.15, uv and PostgreSQL 18. Start with the [database setup](docs/deployment.md#local-setup) to create local roles and databases. Run these commands from the repository root.

```powershell
uv venv --python 3.15
uv pip install -r requirements-dev.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Set the local app password in .env. Run the [migration and grants](docs/deployment.md#local-setup) in a separate terminal, then start the server and open [the job list](http://127.0.0.1:8000/).

```powershell
.\.venv\Scripts\python -m uvicorn jobpipeline.main:app --reload
```

## Tests

Tests select jobpipeline_test before importing the app, require a loopback host and use mocked feed responses. The integration suite covers repeated imports, changed salaries, expired listings, HTML escaping, pagination and private tracker transitions.

```powershell
.\.venv\Scripts\ruff check .
.\.venv\Scripts\python -m pytest -q
```

## Offline ingestion

Use a local development database after migrating and granting permissions. The Remotive fixture intentionally contains one invalid listing, so its run is partial. File mode skips HTTP and leaves the live fetch interval unchanged. It is disabled in production.

```powershell
.\.venv\Scripts\python -m jobpipeline.ingest --source remotive --from-file tests/data/remotive_sample.json
.\.venv\Scripts\python -m jobpipeline.ingest --source arbeitnow --from-file tests/data/arbeitnow_page1.json
psql -h 127.0.0.1 -U jobpipeline_app -d jobpipeline_dev -f scripts/check_duplicates.sql
```

Run the imports twice. The second pass should report zero inserts and updates, and the query should return zero rows. A changed salary updates the existing listing. Unchanged listings refresh their last-seen time without changing their edit time.

Only a complete, nonempty Remotive snapshot without rejected rows can deactivate missing jobs. Use a separate development database when experimenting with smaller complete snapshots. Arbeitnow imports never deactivate missing jobs because the two pages cover only part of its feed.

### Retention

The maintenance command (`python -m jobpipeline.maintenance`) modifies the configured database. It deactivates Arbeitnow jobs unseen for over 14 days, deletes raw snapshots older than 30 days and deletes inactive jobs unseen for over 60 days. The automated test rolls these operations back.

## Search and API

Use the [job board](https://jobpipeline-rrpj.onrender.com/) without JavaScript. Search titles and descriptions, filter by source, tag, job type, posting date or remote work, and share the resulting URL.

- [Search example](https://jobpipeline-rrpj.onrender.com/api/v1/jobs?q=python&limit=5). Pass next_cursor as cursor with the same filters for the next page.
- [Filter counts](https://jobpipeline-rrpj.onrender.com/api/v1/jobs/facets), [sources and terms](https://jobpipeline-rrpj.onrender.com/api/v1/sources) and [import history](https://jobpipeline-rrpj.onrender.com/api/v1/stats/ingestion).
- The single-owner application tracker is optional. It requires HTTPS and separate credentials. See [deployment](docs/deployment.md).

## Sources and limitations

[Remotive](https://github.com/remotive-com/remote-jobs-api) delays its feed by a day. [Arbeitnow](https://www.arbeitnow.com/blog/job-board-api) mainly covers European roles. The importer reads only two Arbeitnow pages, so a missing item alone cannot establish that a job has closed. Salary text is displayed as supplied.

GitHub Actions schedules imports at 07:45 and 19:45 IST and runs retention weekly. Runs may be delayed. [Scheduled workflows can be disabled after 60 days without activity](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows) in a public repository.

Next I would compare search quality across German and English listings and measure how often the same post appears on both feeds. See the [local query measurements](docs/performance.md) and [design decisions](docs/decisions.md).

## How this was built

I started with FastAPI health checks and an initial PostgreSQL schema while learning backend development. I used Codex to extend the schema, implement the importer and website, run tests and deploy the service. The [AI use notes](docs/ai-use.md) describe the work by phase.
