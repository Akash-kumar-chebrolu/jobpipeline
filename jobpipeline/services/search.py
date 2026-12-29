import base64
from datetime import datetime

from fastapi import HTTPException

from jobpipeline.repositories import catalog


def boundary(value: str):
    if not value:
        return None
    try:
        stamp, key = (
            base64.b64decode(value, altchars=b"-_", validate=True).decode().split("|")
        )
        ts = datetime.fromisoformat(stamp)
        if ts.tzinfo is None or not 0 < int(key) < 2**63:
            raise ValueError
        return ts, int(key)
    except (ValueError, OverflowError):
        raise HTTPException(400, "Invalid pagination cursor") from None


async def search(db, filters, **kwargs):
    rows, total = await catalog.find(db, filters, boundary(filters.cursor), **kwargs)
    cursor = None
    if len(rows) > filters.limit:
        rows = rows[: filters.limit]
        last = rows[-1]
        cursor = base64.urlsafe_b64encode(
            f"{last.published_at.isoformat()}|{last.id}".encode()
        ).decode()
    return rows, cursor, total
