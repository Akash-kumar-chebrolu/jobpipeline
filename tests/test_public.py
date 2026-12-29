from datetime import UTC, datetime
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from jobpipeline.db import Session, get_session
from jobpipeline.main import app
from jobpipeline.models import Company, Job, JobSource


@pytest.fixture
async def board(anyio_backend):
    async with Session() as db:
        await db.execute(delete(Job))
        source = await db.scalar(select(JobSource).where(JobSource.code == "remotive"))
        company = Company(name="Studio", name_normalized=uuid4().hex)
        db.add(company)
        await db.flush()
        for i in range(24):
            db.add(
                Job(
                    title="<script>alert(1)</script>"
                    if i == 23
                    else "Python developer",
                    company_id=company.id,
                    source_id=source.id,
                    external_id=str(i),
                    description_html="<script>alert(2)</script><p>Clean</p>",
                    url="https://example.org/jobs",
                    published_at=datetime(2025, 1, 1, tzinfo=UTC),
                    remote=i % 2 == 0,
                    tags=["c++"],
                    employment_type="contract",
                    content_hash="a" * 64,
                )
            )
        await db.flush()
        app.dependency_overrides[get_session] = lambda: db
        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="https://testserver"
            ) as client:
                yield client, db
        finally:
            app.dependency_overrides.clear()
            await db.rollback()


@pytest.mark.anyio
async def test_public_pages(board):
    c, db = board
    home = await c.get("/")
    assert home.status_code == 200
    assert "Older jobs" in home.text
    assert "content-security-policy" in home.headers
    assert "content-security-policy" not in (await c.get("/docs")).headers
    id = await db.scalar(select(Job.id).order_by(Job.id.desc()))
    detail = await c.get(f"/jobs/{id}")
    for r in (home, detail):
        assert "&lt;script&gt;" in r.text and "<script>" not in r.text
    assert "<p>Clean</p>" in detail.text and "alert(2)" not in detail.text
    assert "noindex" in detail.text
    assert (await c.get("/about")).status_code == 200
    assert (await c.get("/jobs/0")).status_code == 404
    assert (await c.get("/robots.txt")).status_code == 200


@pytest.mark.anyio
async def test_api(board):
    c, db = board
    ids = []
    params = {"limit": 5}
    while True:
        rid = str(uuid4())
        r = await c.get("/api/v1/jobs", params=params, headers={"X-Request-ID": rid})
        page = r.json()
        assert page["request_id"] == rid == r.headers["x-request-id"]
        ids.extend(j["id"] for j in page["data"])
        if not page["next_cursor"]:
            break
        assert len(ids) <= 24
        params["cursor"] = page["next_cursor"]
    assert ids == list(await db.scalars(select(Job.id).order_by(Job.id.desc())))
    filtered = await c.get(
        "/api/v1/jobs",
        params=dict(
            q="python",
            source="remotive",
            company=page["data"][0]["company_id"],
            tag="c++",
            remote=True,
            employment_type="contract",
            published_after="2024-01-01",
        ),
    )
    assert len(filtered.json()["data"]) == 12
    for path in ["jobs/facets", "sources", "stats/ingestion", f"jobs/{ids[0]}"]:
        assert (await c.get("/api/v1/" + path)).status_code == 200
    for path, status in [
        ("jobs?cursor=bad", 400),
        ("jobs/9223372036854775807", 404),
        ("jobs?limit=101", 422),
    ]:
        r = await c.get("/api/v1/" + path)
        assert (
            r.status_code == status
            and r.headers["content-type"] == "application/problem+json"
        )
        assert {"type", "title", "status", "detail", "instance"} <= r.json().keys()


@pytest.mark.anyio
async def test_private_tracker(board, monkeypatch):
    import re
    import secrets

    from argon2 import PasswordHasher
    from pydantic import SecretStr
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from jobpipeline.config import settings
    from jobpipeline.models import Application, ApplicationEvent

    c, db = board
    password = secrets.token_urlsafe()
    monkeypatch.setattr(
        settings, "tracker_password_hash", SecretStr(PasswordHasher().hash(password))
    )
    monkeypatch.setattr(
        settings, "session_secret", SecretStr(secrets.token_urlsafe(40))
    )
    factory = async_sessionmaker(
        await db.connection(),
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )

    async def session():
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = session

    def token(r):
        return re.search('name="csrf" value="([^"]+)"', r.text).group(1)

    assert (await c.get("/tracker")).headers["location"] == "/tracker/login"
    login = await c.get("/tracker/login")
    assert (
        await c.post("/tracker/login", data={"password": password, "csrf": "bad"})
    ).status_code == 403
    signed = await c.post(
        "/tracker/login", data={"password": password, "csrf": token(login)}
    )
    assert signed.status_code == 303
    cookie = signed.headers["set-cookie"].lower()
    assert all(v in cookie for v in ("secure", "httponly", "samesite=lax"))
    job_id = await db.scalar(select(Job.id).limit(1))
    detail = await c.get(f"/jobs/{job_id}")
    csrf = token(detail)
    assert (
        await c.post("/tracker/save", data={"csrf": csrf, "job_id": job_id})
    ).status_code == 303
    key = await db.scalar(select(Application.id).where(Application.job_id == job_id))
    for status, expected in [
        ("accepted", 409),
        ("applied", 303),
        ("interview", 303),
        ("offer", 303),
        ("accepted", 303),
        ("withdrawn", 409),
    ]:
        r = await c.post(
            "/tracker/status", data={"key": key, "csrf": csrf, "status": status}
        )
        assert r.status_code == expected
    events = await db.scalars(
        select(ApplicationEvent.status)
        .where(ApplicationEvent.application_id == key)
        .order_by(ApplicationEvent.id)
    )
    assert list(events) == ["wishlist", "applied", "interview", "offer", "accepted"]
    assert (await c.get("/tracker")).status_code == 200
    await c.post("/tracker/logout", data={"csrf": csrf})
    assert (await c.get("/tracker")).status_code == 303
