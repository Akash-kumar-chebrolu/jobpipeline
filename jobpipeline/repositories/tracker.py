from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from jobpipeline.models import Application, ApplicationEvent
from jobpipeline.repositories.catalog import listing


async def save(db, job_id: int):
    job = await listing(db, job_id)
    if not job:
        return False
    stmt = (
        insert(Application)
        .values(job_id=job.id, title=job.title, company=job.company, status="wishlist")
        .on_conflict_do_nothing(index_elements=[Application.job_id])
        .returning(Application.id)
    )
    key = await db.scalar(stmt)
    if key:
        db.add(ApplicationEvent(application_id=key, status="wishlist"))
    return True


async def history(db):
    return (await db.scalars(select(Application).order_by(Application.id.desc()))).all()


async def locked(db, key: int):
    return await db.get(Application, key, with_for_update=True)


def change(db, application, status: str):
    application.status = status
    db.add(ApplicationEvent(application_id=application.id, status=status))
