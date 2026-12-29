import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool

from jobpipeline.config import settings
from jobpipeline.db import get_session
from jobpipeline.repositories import tracker
from jobpipeline.web.routes import render

TRANSITIONS = {
    "wishlist": ("applied", "withdrawn"),
    "applied": ("oa", "interview", "rejected", "withdrawn", "ghosted"),
    "oa": ("interview", "rejected", "withdrawn", "ghosted"),
    "interview": ("offer", "rejected", "withdrawn", "ghosted"),
    "offer": ("accepted", "rejected", "withdrawn"),
    "ghosted": ("applied", "rejected", "withdrawn"),
    "accepted": (),
    "rejected": (),
    "withdrawn": (),
}
router = APIRouter(prefix="/tracker", include_in_schema=False)


def enabled() -> bool:
    return bool(
        settings.tracker_password_hash
        and settings.tracker_password_hash.get_secret_value().startswith("$argon2id$")
        and settings.session_secret
        and len(settings.session_secret.get_secret_value()) >= 32
    )


def verify_csrf(request: Request, csrf: str):
    token = request.session.get("csrf")
    if not token or not secrets.compare_digest(token.encode(), csrf.encode()):
        raise HTTPException(403, "Form expired. Reload and try again.")


@router.get("/login")
async def login(request: Request):
    if not enabled():
        raise HTTPException(404)
    request.session.setdefault("csrf", secrets.token_urlsafe())
    return render(request, "login")


@router.post("/login")
async def authenticate(request: Request, password: str = Form(), csrf: str = Form()):
    if not enabled():
        raise HTTPException(404)
    verify_csrf(request, csrf)
    try:
        await run_in_threadpool(
            PasswordHasher().verify,
            settings.tracker_password_hash.get_secret_value(),
            password,
        )
    except (VerificationError, InvalidHashError):
        raise HTTPException(403, "Sign-in failed.") from None
    request.session.clear()
    request.session.update(owner=True, csrf=secrets.token_urlsafe())
    return RedirectResponse("/tracker", 303)


@router.post("/logout")
async def logout(request: Request, csrf: str = Form()):
    verify_csrf(request, csrf)
    request.session.clear()
    return RedirectResponse("/", 303)


@router.get("")
async def dashboard(request: Request, db=Depends(get_session)):
    return render(
        request, "tracker", entries=await tracker.history(db), choices=TRANSITIONS
    )


@router.post("/save")
async def save(
    request: Request,
    job_id: int = Form(gt=0, le=2**63 - 1),
    csrf: str = Form(),
    db=Depends(get_session),
):
    verify_csrf(request, csrf)
    async with db.begin():
        if not await tracker.save(db, job_id):
            raise HTTPException(404)
    return RedirectResponse("/tracker", 303)


@router.post("/status")
async def status(
    request: Request,
    key: int = Form(gt=0, le=2**63 - 1),
    status: str = Form(),
    csrf: str = Form(),
    db=Depends(get_session),
):
    verify_csrf(request, csrf)
    async with db.begin():
        entry = await tracker.locked(db, key)
        if not entry:
            raise HTTPException(404)
        if status not in TRANSITIONS[entry.status]:
            raise HTTPException(409, "That change is not allowed.")
        tracker.change(db, entry, status)
    return RedirectResponse("/tracker", 303)
