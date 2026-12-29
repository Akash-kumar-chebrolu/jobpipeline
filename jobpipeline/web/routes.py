from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from fastapi.templating import Jinja2Templates

from jobpipeline.config import settings
from jobpipeline.db import get_session
from jobpipeline.repositories import catalog
from jobpipeline.schemas import Filters
from jobpipeline.services.search import search

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
IST = ZoneInfo("Asia/Kolkata")


def age(dt):
    seconds = max(0, int((datetime.now(UTC) - dt).total_seconds()))
    for size, unit in [(86400, "day"), (3600, "hour"), (60, "minute")]:
        if seconds >= size:
            n = seconds // size
            return f"{n} {unit}{'s' if n != 1 else ''} ago"
    return "just now"


def next_run():
    now = datetime.now(UTC)
    times = [
        datetime.combine(now.date(), time.fromisoformat(t.strip()), UTC)
        for t in settings.ingest_schedule_utc.split(",")
    ]
    dt = min(t if t > now else t + timedelta(days=1) for t in times)
    return dt.astimezone(IST).strftime("%I:%M %p").lower().lstrip("0") + " IST"


templates.env.filters.update(
    age=age, exact=lambda d: d.astimezone(IST).strftime("%d %b %Y").lstrip("0")
)


def render(request, name, status=200, **context):
    return templates.TemplateResponse(
        request=request, name=name + ".html", context=context, status_code=status
    )


@router.get("/")
async def home(
    request: Request,
    q: str = Query("", max_length=250),
    source: str = "",
    remote: bool = False,
    employment_type: str = "",
    tag: str = "",
    days: int = 0,
    cursor: str = "",
    db=Depends(get_session),
):
    if days not in (0, 1, 3, 7, 30):
        raise HTTPException(400, "Unknown date range")
    f = Filters(
        q=q,
        source=source,
        remote=True if remote else None,
        employment_type=employment_type,
        tag=tag,
        cursor=cursor,
    )
    now = datetime.now(UTC)
    rows, after, total = await search(
        db, f, count=True, since=now - timedelta(days=days) if days else None
    )
    sources = await catalog.sources(db)
    last = max((s.last_success for s in sources if s.last_success), default=None)
    params = request.url
    return render(
        request,
        "home",
        jobs=rows,
        total=total,
        f=f,
        days=days,
        options=await catalog.facets(db),
        sources=sources,
        last=last,
        stale=last and now - last > timedelta(hours=36),
        refresh=next_run(),
        older="?" + str(params.include_query_params(cursor=after).query)
        if after
        else None,
        newest="/?" + str(params.remove_query_params("cursor").query),
    )


@router.get("/jobs/{id}")
async def detail(request: Request, id: int, db=Depends(get_session)):
    job = await catalog.listing(db, id) if 0 < id < 2**63 else None
    if not job:
        raise HTTPException(404)
    related, _, _ = await search(
        db, Filters(company=job.company_id, limit=5), exclude=id
    )
    from jobpipeline.ingest.normalize import sanitize_html

    return render(
        request,
        "job",
        job=job,
        description=sanitize_html(job.description_html),
        related=related,
    )


@router.get("/about")
async def about(request: Request, db=Depends(get_session)):
    return render(request, "about", sources=await catalog.sources(db))


@router.get("/robots.txt", response_class=PlainTextResponse)
async def robots():
    return "User-agent: *\nAllow: /\nDisallow: /api/\nDisallow: /tracker\n"
