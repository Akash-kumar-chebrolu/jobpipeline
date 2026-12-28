# Development notes

I started with FastAPI health checks, SQLAlchemy models and an initial Alembic migration. I used Codex to extend the schema, implement the import pipeline, website, API and tracker, and help test and deploy the service.

The [integration tests](../tests/test_ingest.py) cover repeat imports, salary changes and partial feeds. The [design notes](decisions.md) explain the trade-offs behind those checks.
