from datetime import UTC, datetime, timedelta

from sqlalchemy import case, func, literal_column, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from jobpipeline.models import Company as C
from jobpipeline.models import IngestRun as R
from jobpipeline.models import Job as J
from jobpipeline.models import JobSource as S
from jobpipeline.schemas import Filters

BASE = (
    select(
        J.id,
        J.title,
        J.company_id,
        C.name.label("company"),
        S.code.label("source"),
        S.name.label("source_name"),
        J.url,
        J.category,
        J.employment_type,
        J.location_raw,
        J.remote,
        J.salary_raw,
        J.tags,
        J.published_at,
        J.is_active,
        J.description_text,
        J.description_html,
    )
    .join(C, J.company_id == C.id)
    .join(S, J.source_id == S.id)
)


async def listing(db: AsyncSession, id: int):
    return (await db.execute(BASE.where(J.id == id))).mappings().one_or_none()


async def find(
    db: AsyncSession, f: Filters, boundary=None, since=None, exclude=None, count=False
):
    stmt = BASE.where(J.is_active)
    for field, value in [
        (S.code, f.source),
        (J.company_id, f.company),
        (J.remote, f.remote),
        (J.employment_type, f.employment_type),
    ]:
        if value is not None and value != "":
            stmt = stmt.where(field == value)
    if f.q.strip():
        stmt = stmt.where(
            J.search_vector.op("@@")(
                func.websearch_to_tsquery(literal_column("'english'"), f.q)
            )
        )
    if f.tag:
        stmt = stmt.where(J.tags.contains([f.tag]))
    if f.published_after:
        stmt = stmt.where(
            J.published_at
            >= datetime.combine(f.published_after, datetime.min.time(), UTC)
        )
    if since:
        stmt = stmt.where(J.published_at >= since)
    if exclude:
        stmt = stmt.where(J.id != exclude)
    total = (
        await db.scalar(select(func.count()).select_from(stmt.subquery()))
        if count
        else None
    )
    if boundary:
        stmt = stmt.where(tuple_(J.published_at, J.id) < tuple_(*boundary))
    result = await db.execute(
        stmt.order_by(J.published_at.desc(), J.id.desc()).limit(f.limit + 1)
    )
    return result.mappings().all(), total


async def facets(db: AsyncSession) -> dict:
    out = {}
    for name, col in [
        ("source", S.code),
        ("remote", J.remote),
        ("employment_type", J.employment_type),
    ]:
        rows = await db.execute(
            select(col, func.count())
            .select_from(J)
            .join(S)
            .where(J.is_active)
            .group_by(col)
            .order_by(col)
        )
        out[name] = {str(k).lower(): v for k, v in rows}
    tag = select(func.unnest(J.tags).label("tag")).where(J.is_active).subquery().c.tag
    out["tags"] = dict(
        (
            await db.execute(
                select(tag, func.count())
                .group_by(tag)
                .order_by(func.count().desc(), tag)
                .limit(20)
            )
        ).all()
    )
    return out


async def sources(db: AsyncSession):
    last = (
        select(func.max(R.finished_at))
        .where(R.source_id == S.id, R.status == "success")
        .scalar_subquery()
    )
    return (
        (
            await db.execute(
                select(
                    S.code,
                    S.name,
                    S.site_url,
                    S.terms_url,
                    S.attribution_text,
                    last.label("last_success"),
                ).order_by(S.name)
            )
        )
        .mappings()
        .all()
    )


async def stats(db: AsyncSession):
    fields = [R.items_seen, R.inserted, R.updated, R.unchanged, R.rejected]
    duplicates = case(
        (
            R.status.in_(("success", "partial")),
            R.items_seen - R.inserted - R.updated - R.unchanged - R.rejected,
        ),
        else_=None,
    ).label("duplicates")
    latest = (
        select(
            S.code.label("source"),
            R.started_at,
            R.finished_at,
            R.status,
            *fields,
            duplicates,
        )
        .join(S)
        .distinct(S.code)
        .order_by(S.code, R.started_at.desc(), R.id.desc())
    )
    totals = select(
        func.count().label("runs"),
        func.coalesce(func.sum(duplicates), 0).label("duplicates"),
        *[func.coalesce(func.sum(c), 0).label(c.key) for c in fields],
    ).where(R.started_at >= datetime.now(UTC) - timedelta(days=7))
    return dict(
        latest=(await db.execute(latest)).mappings().all(),
        totals_7d=(await db.execute(totals)).mappings().one(),
    )
