# Development notes

I built the initial FastAPI service with configuration, database connectivity and health checks. I defined the SQLAlchemy models, wrote the first Alembic migration, set up GitHub Actions CI and deployed the service on Render and Neon.

I used Codex for later implementation work, testing and deployment.

The [integration tests](../tests/test_ingest.py) cover repeat imports, salary changes and partial feeds. The [design notes](decisions.md) explain the trade-offs behind those checks.
