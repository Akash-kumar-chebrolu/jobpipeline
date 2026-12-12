from sqlalchemy import URL
from sqlalchemy.ext.asyncio import create_async_engine

from config import settings

database_url = URL.create(
    drivername="postgresql+asyncpg",
    username="jobpipeline_app",
    password=settings.db_password.get_secret_value(),
    host="127.0.0.1",
    port=5432,
    database="jobpipeline",
)

engine = create_async_engine(database_url)