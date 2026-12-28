"""Convert source records to validated listing fields before persistence."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from html.parser import HTMLParser
from urllib.parse import urlsplit

import nh3

from .base import RawJob


def normalize_company_key(name: str) -> str:
    """Return the whitespace-normalized, casefolded company lookup key."""
    raise NotImplementedError("Phase 4a company key exercise")


def content_hash(fields: dict) -> str:
    canonical = json.dumps(
        fields,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def publication_time(value: str | int) -> datetime:
    try:
        if type(value) is int:
            date = datetime.fromtimestamp(value, UTC)
        elif isinstance(value, str):
            date = datetime.fromisoformat(value)
            date = (
                date.replace(tzinfo=UTC)
                if date.tzinfo is None
                else date.astimezone(UTC)
            )
        else:
            raise ValueError
    except (ValueError, OverflowError, OSError):
        raise ValueError("Invalid publication date") from None
    if date > datetime.now(UTC) + timedelta(days=1):
        raise ValueError("Publication date too far in future")
    return date


def valid_url(value: str) -> bool:
    if any(c.isspace() or ord(c) < 32 for c in value) or "\\" in value:
        return False
    try:
        url = urlsplit(value)
        return (
            url.scheme in {"https", "http"}
            and bool(url.hostname)
            and url.username is None
            and url.port != 0
        )
    except ValueError:
        return False


def sanitize_html(value: str) -> str:
    return nh3.clean(
        value,
        clean_content_tags={"script", "style", "iframe"},
        tags=set("p br ul ol li strong em b i a".split()),
        attributes={"a": {"href"}},
        url_schemes={"http", "https"},
        url_relative="deny",
        attribute_filter=lambda tag, key, val: (
            val if key == "rel" or (key == "href" and valid_url(val)) else None
        ),
        link_rel="nofollow noopener noreferrer",
    )


class _PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag in {"p", "br", "li", "ul", "ol"}:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        self.handle_starttag(tag, [])


def plain_text(clean_html: str) -> str:
    parser = _PlainText()
    parser.feed(clean_html)
    parser.close()
    return " ".join("".join(parser.parts).split())


ARBEITNOW_TYPES = {
    "full time": "full_time",
    "vollzeit": "full_time",
    "part time": "part_time",
    "teilzeit": "part_time",
    "internship": "internship",
    "praktikum": "internship",
    "freelance": "freelance",
}
REMOTIVE_TYPES = {
    k: k for k in ("full_time", "part_time", "contract", "internship", "freelance")
}


def employment_type(source: str, values: tuple[str, ...]) -> str:
    mapping = {"remotive": REMOTIVE_TYPES, "arbeitnow": ARBEITNOW_TYPES}[source]
    matches = {
        mapping[k] for value in values if (k := value.strip().casefold()) in mapping
    }
    return matches.pop() if len(matches) == 1 else "unknown"


def normalize_job(source: str, raw: RawJob) -> dict:
    """Return display name and job fields. Resolve company identity at storage time."""
    title = raw.title.strip()
    company = raw.company_name.strip()
    external_id = raw.external_id.strip()
    url = raw.url.strip()
    if (
        not title
        or not company
        or not external_id
        or len(title) > 255
        or len(company) > 255
    ):
        raise ValueError("Missing identifier or invalid title/company")
    if not valid_url(url):
        raise ValueError("Invalid listing URL")
    published = publication_time(raw.published_at)
    html = sanitize_html(raw.description)
    tags = list(dict.fromkeys(t.strip().lower() for t in raw.tags if t.strip()))[:10]
    fields = dict(
        external_id=external_id,
        title=title,
        company_name=company,
        url=url,
        description_html=html,
        description_text=plain_text(html),
        category=raw.category,
        employment_type=employment_type(source, raw.job_types),
        location_raw=raw.location_raw,
        remote=raw.remote,
        salary_raw=raw.salary_raw,
        tags=tags,
        published_at=published,
    )
    if any(isinstance(v, str) and "\x00" in v for v in [*fields.values(), *tags]):
        raise ValueError("NUL character in listing")
    fields["content_hash"] = content_hash(
        fields | {"published_at": published.isoformat()}
    )
    return fields
