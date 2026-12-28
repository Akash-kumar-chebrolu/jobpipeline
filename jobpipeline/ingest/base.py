"""Shared feed contract. Raw descriptions are untrusted HTML."""

from dataclasses import dataclass
from typing import Protocol

import httpx

type Item = dict[str, object]


@dataclass(frozen=True)
class FetchResult:
    items: list[object]
    complete: bool
    http_status: int | None


@dataclass(frozen=True)
class RawJob:
    external_id: str
    company_name: str
    title: str
    url: str
    published_at: str | int
    remote: bool
    description: str = ""
    tags: tuple[str, ...] = ()
    job_types: tuple[str, ...] = ()
    category: str | None = None
    location_raw: str | None = None
    salary_raw: str | None = None


class Adapter(Protocol):
    code: str
    envelope: str
    id_field: str
    complete: bool
    retry_delays: tuple[float, ...]

    async def fetch(self, client: httpx.AsyncClient) -> FetchResult: ...
    def to_raw(self, item: object) -> RawJob: ...


def require_item(item: object) -> Item:
    if not isinstance(item, dict):
        raise ValueError("Expected a job object")
    return item


def required(item: Item, key: str) -> str:
    value = item.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing or invalid {key}")
    return value.strip()


def optional(value: object) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def strings(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(v for v in value if isinstance(v, str) and v.strip())
