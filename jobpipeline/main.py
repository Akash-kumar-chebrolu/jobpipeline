import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy.exc import SQLAlchemyError

from jobpipeline.db import database_ready, engine

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Application starting")

    try:
        yield
    finally:
        await engine.dispose()
        logger.info("Application shutting down")


app = FastAPI(lifespan=lifespan)


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/docs")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/health/db")
async def database_health():

    try:
        if await database_ready():
            return {"status": "ok", "database": "connected"}
        else:
            raise HTTPException(status_code=503, detail="Unexpected database response")
    except (SQLAlchemyError, OSError):
        raise HTTPException(status_code=503, detail="Database unavailable")
