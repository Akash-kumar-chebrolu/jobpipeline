from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class Filters(BaseModel):
    q: str = Field("", max_length=250)
    source: str = ""
    company: int | None = Field(None, gt=0, le=2**63 - 1)
    tag: str = ""
    remote: bool | None = None
    employment_type: str = ""
    published_after: date | None = None
    cursor: str = ""
    limit: int = Field(20, ge=1, le=100)


class Listing(BaseModel):
    id: int
    title: str
    company_id: int
    company: str
    source: str
    source_name: str
    url: str
    category: str | None
    employment_type: str
    location_raw: str | None
    remote: bool
    salary_raw: str | None
    tags: list[str]
    published_at: datetime
    is_active: bool
    description_text: str


class Page(BaseModel):
    data: list[Listing]
    next_cursor: str | None
    attribution: str = (
        "Listings from Remotive and Arbeitnow. Each item links to its original post."
    )
    request_id: str


class Facets(BaseModel):
    source: dict[str, int]
    remote: dict[str, int]
    employment_type: dict[str, int]
    tags: dict[str, int]


class Source(BaseModel):
    code: str
    name: str
    site_url: str
    terms_url: str
    attribution_text: str
    last_success: datetime | None


class Run(BaseModel):
    source: str
    started_at: datetime
    finished_at: datetime | None
    status: Literal["success", "partial", "skipped", "failed", "running"]
    items_seen: int
    inserted: int
    updated: int
    unchanged: int
    rejected: int
    duplicates: int | None


class Stats(BaseModel):
    latest: list[Run]
    totals_7d: dict[str, int]
