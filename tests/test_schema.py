from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from jobpipeline.db import Session
from jobpipeline.models import Company, IngestRun, Job, JobSource, RawPayload


@pytest.mark.anyio
async def test_seeded_sources_and_listing_constraints():
    # Closing without commit rolls back every fixture row.
    async with Session() as session:
        sources = {s.code: s for s in await session.scalars(select(JobSource))}
        assert {"remotive", "arbeitnow"} <= sources.keys()
        source = sources["remotive"]
        assert source.min_fetch_interval_s == 21600
        key = uuid4().hex
        company = Company(name="Example", name_normalized=key)
        run = IngestRun(source_id=source.id)
        session.add_all([company, run])
        await session.flush()
        assert run.status == "running" and run.inserted == 0
        fields = dict(
            company_id=company.id,
            source_id=source.id,
            external_id=key,
            title="Backend developer",
            description_text="Python",
            url="https://example.org/job",
            published_at=run.started_at,
            remote=True,
            content_hash="a" * 64,
        )
        job = Job(**fields)
        raw = dict(
            run_id=run.id,
            source_id=source.id,
            external_id=key,
            payload={"id": key},
            payload_hash="b" * 64,
        )
        session.add_all([job, RawPayload(**raw)])
        await session.flush()
        assert job.tags == [] and job.employment_type == "unknown"
        query = text(
            "SELECT search_vector @@ plainto_tsquery('english', 'developer python') FROM jobs WHERE id=:id"
        )
        assert await session.scalar(query, {"id": job.id})
        job.description_text = "SQL"
        await session.flush()
        assert not await session.scalar(query, {"id": job.id})

        for row, constraint in [
            (Job(**fields), "uq_jobs_source_external_id"),
            (RawPayload(**raw), "uq_raw_payloads_source_item_hash"),
            (
                Company(name="Alias", name_normalized=key),
                "uq_companies_name_normalized",
            ),
            (IngestRun(source_id=source.id, status="invalid"), "ck_ingest_runs_status"),
            (
                Job(
                    **(
                        fields
                        | {"external_id": key + "2", "employment_type": "invalid"}
                    )
                ),
                "ck_jobs_employment_type",
            ),
        ]:
            with pytest.raises(IntegrityError, match=constraint):
                async with session.begin_nested():
                    session.add(row)
                    await session.flush()
