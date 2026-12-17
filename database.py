import ssl
from sqlalchemy import URL
from sqlalchemy.ext.asyncio import create_async_engine

from config import settings

ssl_context = ssl.create_default_context() if settings.db_ssl else False

database_url = URL.create(
    drivername="postgresql+asyncpg",
    username=settings.db_user,
    password=settings.db_password.get_secret_value(),
    host=settings.db_host,
    port=settings.db_port,
    database=settings.db_name,
)

engine = create_async_engine(
    database_url, 
    connect_args={"ssl": ssl_context},
)
