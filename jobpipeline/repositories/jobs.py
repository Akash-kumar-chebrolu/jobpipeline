from sqlalchemy import Boolean, func, literal_column, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from jobpipeline.models import Job


async def upsert(session: AsyncSession, rows: list[dict]) -> dict[str, bool]:
    """Return changed external IDs mapped to True for insert, False for update.

    Omit unchanged IDs. Input is one deduplicated batch for a single source.
    """
    if not rows:
        return {}
    stmt = insert(Job).values(rows)
    incoming = stmt.excluded
    mutable = (
        "company_id",
        "title",
        "description_html",
        "description_text",
        "url",
        "category",
        "employment_type",
        "location_raw",
        "remote",
        "salary_raw",
        "tags",
        "published_at",
        "content_hash",
    )
    changes = {key: incoming[key] for key in mutable}
    changes.update(last_seen_at=func.now(), updated_at=func.now(), is_active=True)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_jobs_source_external_id",
        set_=changes,
        where=Job.content_hash.is_distinct_from(incoming.content_hash),
    )
    # PostgreSQL returns no row for a conflict skipped by the hash predicate.
    inserted = literal_column("xmax = 0", type_=Boolean).label("inserted")
    result = await session.execute(stmt.returning(Job.external_id, inserted))
    return dict(result.all())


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
