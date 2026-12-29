from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from jobpipeline.models import Company


async def resolve(session, names: dict[str, str]) -> dict[str, int]:
    if not names:
        return {}
    values = [dict(name_normalized=k, name=v) for k, v in names.items()]
    await session.execute(
        insert(Company)
        .values(values)
        .on_conflict_do_nothing(index_elements=[Company.name_normalized])
    )
    result = await session.execute(
        select(Company.name_normalized, Company.id).where(
            Company.name_normalized.in_(names.keys())
        )
    )
    return dict(result.all())
