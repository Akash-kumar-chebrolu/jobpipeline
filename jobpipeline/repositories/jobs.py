from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession

from jobpipeline.models import Job


async def upsert(session: AsyncSession, rows: list[dict]) -> dict[str, bool]:
    """Return changed external IDs mapped to True for insert, False for update.

    Omit unchanged IDs. Input is one deduplicated batch for a single source.
    """
    raise NotImplementedError("Phase 4b jobs upsert exercise")


async def refresh(session, source_id, unchanged, seen, complete):
    if unchanged:
        await session.execute(
            update(Job)
            .where(Job.source_id == source_id, Job.external_id.in_(unchanged))
            .values(last_seen_at=func.now(), is_active=True)
        )
    if complete and seen:
        await session.execute(
            update(Job)
            .where(
                Job.source_id == source_id, Job.is_active, Job.external_id.not_in(seen)
            )
            .values(is_active=False, updated_at=func.now())
        )
