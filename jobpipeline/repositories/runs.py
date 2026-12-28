from contextlib import asynccontextmanager

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from jobpipeline.db import engine
from jobpipeline.models import JobSource, RawPayload

LOCK_ID = 71425382


@asynccontextmanager
async def ingestion_lock():
    # Session locks belong to the physical connection, even after commit.
    async with engine.connect() as conn:
        acquired = await conn.scalar(select(func.pg_try_advisory_lock(LOCK_ID)))
        try:
            await conn.commit()
            yield acquired
        finally:
            if acquired:
                try:
                    await conn.scalar(select(func.pg_advisory_unlock(LOCK_ID)))
                except BaseException:
                    await conn.invalidate()
                    raise


async def get_source(session, code):
    return (
        await session.scalars(select(JobSource).where(JobSource.code == code))
    ).one()


async def save_payloads(session, rows):
    if rows:
        await session.execute(
            insert(RawPayload).on_conflict_do_nothing(
                constraint="uq_raw_payloads_source_item_hash"
            ),
            rows,
        )
