import json
import logging
import secrets
from contextlib import asynccontextmanager
from http import HTTPStatus
from pathlib import Path
from time import monotonic
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

from jobpipeline.api.routes import router as api
from jobpipeline.config import settings
from jobpipeline.db import database_ready, engine
from jobpipeline.diagnostics import log_failure
from jobpipeline.web.routes import render
from jobpipeline.web.routes import router as web
from jobpipeline.web.tracker import enabled
from jobpipeline.web.tracker import router as tracker

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        yield
    finally:
        await engine.dispose()


app = FastAPI(lifespan=lifespan)
app.mount(
    "/static",
    StaticFiles(directory=Path(__file__).parent / "web" / "static"),
    name="static",
)
app.include_router(web)
app.include_router(api)
app.include_router(tracker)


def problem(request, status, detail):
    title = HTTPStatus(status).phrase
    if request.url.path.startswith("/api/"):
        return JSONResponse(
            dict(
                type="about:blank",
                title=title,
                status=status,
                detail=detail,
                instance=request.url.path,
            ),
            status_code=status,
            media_type="application/problem+json",
        )
    if request.url.path.startswith("/health"):
        return JSONResponse({"detail": detail}, status_code=status)
    return render(request, "error", status, heading=title, message=detail)


@app.exception_handler(StarletteHTTPException)
async def http_error(request, exc):
    return problem(
        request,
        exc.status_code,
        "This page could not be found." if exc.status_code == 404 else str(exc.detail),
    )


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return problem(request, 422, "Check the supplied parameters and try again.")


@app.middleware("http")
async def headers(request: Request, call_next):
    start = monotonic()
    try:
        rid = str(UUID(request.headers.get("X-Request-ID", "")))
    except ValueError:
        rid = str(uuid4())
    request.state.request_id = rid
    request.state.owner = enabled() and request.session.get("owner") is True
    try:
        if (
            request.url.path.startswith("/tracker")
            and request.url.path != "/tracker/login"
            and not request.state.owner
        ):
            response = RedirectResponse("/tracker/login", 303)
        else:
            response = await call_next(request)
        if request.state.owner or request.url.path.startswith("/tracker"):
            response.headers["Cache-Control"] = "private, no-store"
    except Exception as exc:
        log_failure(logger, f"Request failure {rid}", exc)
        response = problem(
            request, 500, "This page could not load. Please try again later."
        )
    response.headers.update(
        {
            "X-Request-ID": rid,
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "strict-origin-when-cross-origin",
        }
    )
    if not request.url.path.startswith(("/docs", "/redoc")):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self'; style-src 'self'; script-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
        )
    logger.info(
        json.dumps(
            dict(
                request_id=rid,
                method=request.method,
                path=request.url.path,
                status=response.status_code,
                duration_ms=round((monotonic() - start) * 1000, 2),
            )
        )
    )
    return response


@app.get("/health", summary="Check application liveness")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/db", summary="Check database connectivity")
async def database_health() -> dict[str, str]:
    try:
        if await database_ready():
            return {"status": "ok", "database": "connected"}
        raise HTTPException(503, "Unexpected database response")
    except (SQLAlchemyError, OSError) as exc:
        log_failure(logger, "Database health check failed", exc)
        raise HTTPException(503, "Database unavailable") from None


app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret.get_secret_value()
    if enabled()
    else secrets.token_urlsafe(48),
    session_cookie="__Host-jp",
    max_age=28800,
    same_site="lax",
    https_only=True,
)
