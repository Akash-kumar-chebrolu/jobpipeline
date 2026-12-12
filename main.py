from contextlib import asynccontextmanager
from sqlalchemy.exc import SQLAlchemyError

from fastapi import FastAPI, HTTPException

from sqlalchemy import text

from database import engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Application starting")

    try:
        yield
    finally:
        await engine.dispose()
        print("Application shutting down")


app = FastAPI(lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/health/db")
async def database_health():

    try:
        async with engine.connect() as connection:
            result = await connection.scalar(text("SELECT 1"))
            if result == 1:
                return {"status": "ok", "database": "connected"}
            else:
                raise HTTPException(
                    status_code=503, detail="Unexpected database response"
                )
    except (SQLAlchemyError, OSError):
        raise HTTPException(status_code=503, detail="Database unavailable")
