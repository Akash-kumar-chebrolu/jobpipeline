import asyncio

import asyncpg

from config import settings


async def check_connection():
    connection = await asyncpg.connect(
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_user,
        password=settings.db_password.get_secret_value(),
        database=settings.db_name,
    )
    try:
        result = await connection.fetchval("SELECT 1;")
        print(result)
    finally:
        await connection.close()
        


if __name__ == "__main__":
    asyncio.run(check_connection())
