import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from jobpipeline.db import Session, engine
from jobpipeline.models import Job, JobSource, RawPayload


async def maintain(session: AsyncSession, now: datetime) -> dict[str, int]:
    source = select(JobSource.id).where(JobSource.code == "arbeitnow").scalar_subquery()
    expired = await session.execute(
        update(Job)
        .where(
            Job.source_id == source,
            Job.is_active,
            Job.last_seen_at < now - timedelta(days=14),
        )
        .values(is_active=False, updated_at=now)
    )
    payloads = await session.execute(
        delete(RawPayload).where(RawPayload.fetched_at < now - timedelta(days=30))
    )
    jobs = await session.execute(
        delete(Job).where(~Job.is_active, Job.last_seen_at < now - timedelta(days=60))
    )
    return {
        "deactivated": expired.rowcount,
        "deleted_payloads": payloads.rowcount,
        "deleted_jobs": jobs.rowcount,
    }


async def main():
    try:
        async with Session.begin() as session:
            counts = await maintain(session, datetime.now(UTC))
        for name, count in counts.items():
            print(f"{name}={count}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
