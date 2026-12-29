from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from jobpipeline.db import Session
from jobpipeline.maintenance import maintain
from jobpipeline.models import Company, IngestRun, Job, JobSource, RawPayload


@pytest.mark.anyio
async def test_retention_boundaries():
    now = datetime(2025, 1, 1, tzinfo=UTC)
    async with Session() as session:
        sources = {s.code: s.id for s in await session.scalars(select(JobSource))}
        company = Company(name="Test", name_normalized=uuid4().hex)
        run = IngestRun(source_id=sources["remotive"])
        session.add_all([company, run])
        await session.flush()
        jobs = []
        for code, age, active in [
            ("arbeitnow", 14, True),
            ("arbeitnow", 15, True),
            ("remotive", 61, True),
            ("remotive", 60, False),
            ("remotive", 61, False),
        ]:
            job = Job(
                company_id=company.id,
                source_id=sources[code],
                external_id=uuid4().hex,
                title="Test",
                url="https://example.org",
                remote=True,
                content_hash="a" * 64,
                published_at=now,
                last_seen_at=now - timedelta(days=age),
                is_active=active,
            )
            session.add(job)
            jobs.append(job)
        for age in (30, 31):
            session.add(
                RawPayload(
                    source_id=run.source_id,
                    run_id=run.id,
                    external_id=uuid4().hex,
                    payload={},
                    payload_hash="b" * 64,
                    fetched_at=now - timedelta(days=age),
                )
            )
        await session.flush()
        ids = [job.id for job in jobs]
        await maintain(session, now)
        result = await session.execute(
            select(Job.id, Job.is_active).where(Job.id.in_(ids))
        )
        assert dict(result.all()) == dict(
            zip(ids[:4], [True, False, True, False], strict=True)
        )
        assert (
            await session.scalars(
                select(RawPayload.fetched_at).where(RawPayload.run_id == run.id)
            )
        ).all() == [now - timedelta(days=30)]
        await session.rollback()
