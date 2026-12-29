# JobPipeline

[![JobPipeline CI](https://github.com/Akash-kumar-chebrolu/jobpipeline/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Akash-kumar-chebrolu/jobpipeline/actions/workflows/ci.yml)

JobPipeline imports listings from Remotive and Arbeitnow into a searchable job board and JSON API. Changed listings are updated in place, and repeat imports do not create duplicates.

**[Browse jobs](https://jobpipeline-rrpj.onrender.com/)** | [API docs](https://jobpipeline-rrpj.onrender.com/docs) | [Health](https://jobpipeline-rrpj.onrender.com/health) | [Database health](https://jobpipeline-rrpj.onrender.com/health/db)

[![JobPipeline job board](docs/screenshot.png)](https://jobpipeline-rrpj.onrender.com/)

**Stack:** Python 3.15, FastAPI, async SQLAlchemy 2.0 with asyncpg, PostgreSQL 18 on Neon, Alembic, pytest, GitHub Actions and Render.

The site runs on Render's free plan, which sleeps after 15 minutes without traffic. The first visit after a quiet spell can take up to a minute.

## How it works

```text
GET / and /api/v1/jobs -> shared search -> PostgreSQL
GET /health     -> FastAPI process check
GET /health/db  -> SQLAlchemy async engine -> PostgreSQL SELECT 1
Feed or JSON file -> adapter -> validation and sanitization -> PostgreSQL
```

The database probe checks connectivity. It does not check schema permissions or whether listings exist.

## Design notes

- **Listing identity.** `(source_id, external_id)` is unique because two providers can reuse an ID. On a conflict, the importer compares content hashes, so an unchanged listing gets a new last-seen time without changing its edit time.
- **Transactions.** Each live attempt is recorded before fetching. Listings, raw snapshots and final counts are committed together, so a failed batch rolls back without losing the attempt history.
- **Source limits.** Every listing links to its original post and names the provider. To respect Remotive's rate limits, imports run twice a day with one retry after 30 seconds for transient failures.
- **Missing jobs.** Absent Remotive listings are deactivated only after a complete, nonempty import with no rejected items. Arbeitnow listings use a 14-day cutoff because only two pages are fetched.
- **Search and paging.** PostgreSQL full-text search avoids running a separate search service. Pages are ordered by publication time and ID to break ties. The trade-off is that readers can follow a cursor but cannot jump directly to a page number.

More detail: [design decisions](docs/decisions.md) and the [query benchmark](docs/performance.md).

## Database schema

Each distinct raw payload is stored once per source and listing. The search vector and tags have GIN indexes, and a partial index covers active listings ordered by publication time and ID.

## Feed adapters

The adapters convert source-specific fields into immutable raw job records. The records still contain untrusted HTML and source timestamps. They are not ready to render or store.

| Source | Coverage | Retry delays |
| --- | --- | --- |
| [Remotive](https://remotive.com/) | Full feed | 30 seconds, once |
| [Arbeitnow](https://www.arbeitnow.com/) | Pages 1 and 2, one second apart | 1, 2 and 4 seconds with up to 30% jitter |

Only timeouts, network failures (including interrupted downloads), remote protocol errors and 5xx responses trigger retries. A missing list or failed second page fails the fetch. Offline tests use synthetic JSON under `tests/data/` and HTTPX MockTransport. Run them with `.\.venv\Scripts\python -m pytest tests/unit -q`. Keep real downloads under the ignored `practice/` directory.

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

Use a separate development database for smaller Remotive snapshots. A valid subset can deactivate other listings if the importer treats it as a complete feed.

### Retention

The maintenance command (`python -m jobpipeline.maintenance`) modifies the configured database. It deactivates Arbeitnow jobs unseen for over 14 days, deletes raw snapshots older than 30 days and deletes inactive jobs unseen for over 60 days. The automated test rolls these operations back.

## Search and API

Use the [job board](https://jobpipeline-rrpj.onrender.com/) without JavaScript. Search titles and descriptions, filter by source, tag, job type, posting date or remote work, and share the resulting URL.

- [Search example](https://jobpipeline-rrpj.onrender.com/api/v1/jobs?q=python&limit=5). Pass next_cursor as cursor with the same filters for the next page.
- [Filter counts](https://jobpipeline-rrpj.onrender.com/api/v1/jobs/facets), [sources and terms](https://jobpipeline-rrpj.onrender.com/api/v1/sources) and [import history](https://jobpipeline-rrpj.onrender.com/api/v1/stats/ingestion).
- The single-owner application tracker is optional and switched off on the live site. It requires HTTPS and separate credentials. See [deployment](docs/deployment.md).

## Sources and limitations

[Remotive](https://github.com/remotive-com/remote-jobs-api) delays its feed by a day. [Arbeitnow](https://www.arbeitnow.com/blog/job-board-api) mainly covers European roles. The importer reads only two Arbeitnow pages, so a missing item alone cannot establish that a job has closed. Salary text is displayed as supplied.

GitHub Actions schedules imports at 07:45 and 19:45 IST and runs retention weekly. Runs may be delayed. [Scheduled workflows can be disabled after 60 days without activity](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows) in a public repository.

## Development

I built the FastAPI foundation, initial schema and CI pipeline, and deployed the first version on Render and Neon. I used Codex during [development and testing](docs/ai-use.md).

Next I would compare search quality across German and English listings and measure how often the same post appears on both feeds.
