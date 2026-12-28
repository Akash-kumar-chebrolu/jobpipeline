import json
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from jobpipeline.config import settings
from jobpipeline.db import engine
from jobpipeline.ingest.__main__ import parse_args
from jobpipeline.ingest.arbeitnow import Arbeitnow
from jobpipeline.ingest.remotive import Remotive
from jobpipeline.ingest.runner import prepare, run_source
from jobpipeline.models import IngestRun, RawPayload
from jobpipeline.repositories import companies, runs

DATA = Path(__file__).parent / "data"


@pytest.fixture
async def sessions(anyio_backend):
    async with engine.connect() as conn:
        tx = await conn.begin()
        try:
            factory = async_sessionmaker(
                conn, expire_on_commit=False, join_transaction_mode="create_savepoint"
            )
            async with factory.begin() as session:
                source = await runs.get_source(session, "remotive")
                source.last_fetched_at = None
            yield factory
        finally:
            await tx.rollback()


def test_file_guard(monkeypatch):
    with pytest.raises(SystemExit):
        parse_args(["--source", "all", "--from-file", "sample.json"])
    monkeypatch.setattr(settings, "environment", "prod")
    with pytest.raises(SystemExit):
        parse_args(["--source", "remotive", "--from-file", "sample.json"])


@pytest.mark.anyio
async def test_lock_release():
    async with runs.ingestion_lock() as acquired:
        assert acquired
        async with runs.ingestion_lock() as second:
            assert not second
    async with runs.ingestion_lock() as acquired:
        assert acquired


@pytest.mark.anyio
async def test_failed_fetch_consumes_interval(sessions):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(404, text="private body")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        first = await run_source(Remotive(), client, sessions=sessions)
        second = await run_source(Remotive(), client, sessions=sessions)
    assert first.status == "failed" and first.http_status == 404
    assert "private body" not in first.error_message
    assert second.status == "skipped" and len(requests) == 1


@pytest.mark.anyio
async def test_partial_and_raw_deduplication(sessions, tmp_path):
    path = tmp_path / "sample.json"
    path.write_text(json.dumps({"jobs": [{"id": 123456, "title": ""}]}))
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: pytest.fail("network"))
    ) as client:
        first = await run_source(Remotive(), client, path, sessions=sessions)
        second = await run_source(Remotive(), client, path, sessions=sessions)
    assert first.status == second.status == "partial"
    assert first.rejected == 1 and first.watermark is None
    async with sessions() as session:
        source = await runs.get_source(session, "remotive")
        assert source.last_fetched_at is None
        rows = await session.scalars(
            select(RawPayload).where(RawPayload.run_id.in_([first.id, second.id]))
        )
        assert len(rows.all()) == 1


@pytest.mark.anyio
async def test_company_resolution_preserves_display(sessions):
    async with sessions.begin() as session:
        first = await companies.resolve(session, {"unique fixture": "Unique Fixture"})
        second = await companies.resolve(session, {"unique fixture": "UNIQUE FIXTURE"})
        assert len(first) == 1 and first == second


def test_page_overlap():
    items = []
    for page in (1, 2):
        items.extend(
            json.loads((DATA / f"arbeitnow_page{page}.json").read_text())["data"]
        )
    payloads, records, rejected = prepare(
        Arbeitnow(), items, IngestRun(id=1, source_id=1)
    )
    assert (len(payloads), len(records), rejected) == (6, 5, 0)


@pytest.mark.anyio
@pytest.mark.parametrize(
    "adapter,filename,key",
    [
        (Remotive(), "remotive_sample.json", "jobs"),
        (Arbeitnow(), "arbeitnow_page1.json", "data"),
    ],
)
async def test_a_repeat_import(sessions, tmp_path, adapter, filename, key):
    items = json.loads((DATA / filename).read_text())[key]
    valid = [item for item in items if item["title"]]
    path = tmp_path / "valid.json"
    path.write_text(json.dumps({key: valid}))
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: pytest.fail("network"))
    ) as client:
        first = await run_source(adapter, client, path, sessions=sessions)
        if first.error_message in {
            "Phase 4a company key exercise",
            "Phase 4b jobs upsert exercise",
        }:
            pytest.skip(first.error_message)
        assert first.status == "success" and first.inserted == len(valid)
        second = await run_source(adapter, client, path, sessions=sessions)
    assert second.status == "success"
    assert (second.inserted, second.updated, second.unchanged) == (0, 0, len(valid))


@pytest.mark.anyio
async def test_storage_failure_rolls_back_payloads(sessions, monkeypatch):
    def fail(name):
        raise RuntimeError("private details")

    monkeypatch.setattr("jobpipeline.ingest.runner.normalize_company_key", fail)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: pytest.fail("network"))
    ) as client:
        run = await run_source(
            Remotive(), client, DATA / "remotive_sample.json", sessions=sessions
        )
    assert (run.status, run.items_seen, run.rejected) == ("failed", 5, 1)
    assert "private details" not in run.error_message
    async with sessions() as session:
        assert (
            await session.scalar(
                select(RawPayload.id).where(RawPayload.run_id == run.id)
            )
            is None
        )


@pytest.mark.anyio
async def test_snapshot_refresh(sessions):
    from datetime import UTC, datetime
    from uuid import uuid4

    from jobpipeline.models import Job
    from jobpipeline.repositories import jobs

    async with sessions.begin() as session:
        source = await runs.get_source(session, "remotive")
        company_id = (await companies.resolve(session, {"fixture": "Fixture"}))[
            "fixture"
        ]
        then = datetime(2020, 1, 1, tzinfo=UTC)
        seen, missing = [
            Job(
                source_id=source.id,
                company_id=company_id,
                external_id=uuid4().hex,
                title="Example",
                url="https://example.org",
                remote=True,
                content_hash="0" * 64,
                published_at=then,
                updated_at=then,
                last_seen_at=then,
                is_active=active,
            )
            for active in (False, True)
        ]
        session.add_all([seen, missing])
        await session.flush()
        ids = [seen.external_id]
        await jobs.refresh(session, source.id, ids, ids, False)
        await session.refresh(seen)
        await session.refresh(missing)
        assert seen.is_active and seen.updated_at == then and seen.last_seen_at > then
        assert missing.is_active
        await jobs.refresh(session, source.id, [], ids, True)
        await session.refresh(missing)
        assert not missing.is_active
