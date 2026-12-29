from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from jobpipeline.db import get_session
from jobpipeline.repositories import catalog
from jobpipeline.schemas import Facets, Filters, Listing, Page, Source, Stats
from jobpipeline.services.search import search

router = APIRouter(prefix="/api/v1")
DB = Annotated[AsyncSession, Depends(get_session)]


@router.get(
    "/jobs", response_model=Page, summary="Search active listings, newest first"
)
async def jobs(request: Request, db: DB, filters: Annotated[Filters, Query()]):
    rows, cursor, _ = await search(db, filters)
    return dict(data=rows, next_cursor=cursor, request_id=request.state.request_id)


@router.get(
    "/jobs/facets", response_model=Facets, summary="Count active listings by filter"
)
async def facets(db: DB):
    return await catalog.facets(db)


@router.get("/jobs/{id}", response_model=Listing, summary="Read one listing")
async def listing(db: DB, id: Annotated[int, Path(gt=0, le=2**63 - 1)]):
    row = await catalog.listing(db, id)
    if not row:
        raise HTTPException(404, "Listing not found")
    return row


@router.get(
    "/sources",
    response_model=list[Source],
    summary="List providers and their last successful imports",
)
async def sources(db: DB):
    return await catalog.sources(db)


@router.get(
    "/stats/ingestion",
    response_model=Stats,
    summary="Read latest runs and seven-day import totals",
)
async def stats(db: DB):
    return await catalog.stats(db)
