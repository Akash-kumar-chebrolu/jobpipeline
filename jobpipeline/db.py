import ssl

from sqlalchemy import URL, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from jobpipeline.config import settings


def make_engine(*, migration=False):
    user, password = settings.db_user, settings.db_password
    if migration:
        user = settings.db_migration_user or user
        password = settings.db_migration_password or password
    url = URL.create(
        "postgresql+asyncpg",
        username=user,
        password=password.get_secret_value(),
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
    )
    options = (
        {"poolclass": NullPool} if migration or settings.environment == "test" else {}
    )
    return create_async_engine(
        url,
        hide_parameters=True,
        pool_pre_ping=True,
        connect_args={
            "ssl": ssl.create_default_context() if settings.db_ssl else False
        },
        **options,
    )


engine = make_engine()
Session = async_sessionmaker(engine, expire_on_commit=False)


async def get_session():
    async with Session() as session:
        yield session


async def database_ready():
    async with engine.connect() as connection:
        return await connection.scalar(text("SELECT 1")) == 1
