from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from jobpipeline.ingest.base import RawJob
from jobpipeline.ingest.normalize import (
    content_hash,
    employment_type,
    normalize_job,
    plain_text,
    publication_time,
    sanitize_html,
)

RAW = RawJob(
    "101",
    "  Cedar  Labs ",
    " Engineer ",
    "https://example.org/1",
    "2025-01-01T00:00:00",
    True,
)


def test_dates():
    expected = datetime(2025, 1, 1, tzinfo=UTC)
    for value in (1735689600, "2025-01-01T00:00:00", "2025-01-01T05:30:00+05:30"):
        assert publication_time(value) == expected


@pytest.mark.parametrize(
    "value", ["bad", 10**40, True, (datetime.now(UTC) + timedelta(days=2)).isoformat()]
)
def test_bad_dates(value):
    with pytest.raises(ValueError):
        publication_time(value)


@pytest.mark.parametrize(
    "field,value",
    [
        ("external_id", " "),
        ("company_name", ""),
        ("title", ""),
        ("title", "a" * 256),
        ("title", "a\x00"),
        ("url", "javascript:alert(1)"),
        ("url", "http://"),
        ("url", "https://example.org:bad"),
        ("url", "/local"),
    ],
)
def test_invalid_fields(field, value):
    with pytest.raises(ValueError):
        normalize_job("remotive", replace(RAW, **{field: value}))


def test_html():
    clean = sanitize_html(
        """<script>alert(1)</script><iframe>bad</iframe><p onclick="bad()">Py<b>thon</b> &amp; SQL<br> API</p><img src=x onerror=bad()><a href="https://example.org">Link</a>"""
    )
    assert plain_text(clean) == "Python & SQL API Link"
    assert (
        'rel="nofollow noopener noreferrer"' in clean
        and 'href="https://example.org"' in clean
    )
    assert all(
        bad not in clean for bad in ("script", "iframe", "onclick", "img", "onerror")
    )
    assert sanitize_html(clean) == clean


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "//example.org",
        "/x",
        "mailto:a@example.org",
        "data:text/html,x",
    ],
)
def test_unsafe_links(url):
    assert "href" not in sanitize_html(f'<a href="{url}">x</a>')


@pytest.mark.parametrize(
    "kind,expected",
    [
        ("VOLLZEIT", "full_time"),
        ("Full Time", "full_time"),
        ("Teilzeit", "part_time"),
        ("Part Time", "part_time"),
        ("Praktikum", "internship"),
        ("internship", "internship"),
        ("Freelance", "freelance"),
        ("not full time", "unknown"),
    ],
)
def test_type(kind, expected):
    assert employment_type("arbeitnow", (kind,)) == expected


def test_remotive_and_ambiguous_types():
    for kind in ("full_time", "part_time", "contract", "internship", "freelance"):
        assert employment_type("remotive", (kind,)) == kind
    assert employment_type("arbeitnow", ("Vollzeit", "Teilzeit")) == "unknown"
    assert employment_type("remotive", ()) == "unknown"


def test_fields_and_hash():
    raw = replace(
        RAW, tags=(" C++ ", "c++", "C#", "", *map(str, range(20))), salary_raw=" USD 5 "
    )
    row = normalize_job("remotive", raw)
    assert row["company_name"] == "Cedar  Labs" and row["salary_raw"] == " USD 5 "
    assert row["tags"] == ["c++", "c#", *map(str, range(8))]
    assert (
        row["remote"]
        and not normalize_job("arbeitnow", replace(raw, remote=False))["remote"]
    )
    assert row == normalize_job("remotive", replace(raw, published_at=1735689600))
    assert row["content_hash"] != normalize_job("remotive", RAW)["content_hash"]
    assert content_hash({"a": 1, "b": 2}) == content_hash({"b": 2, "a": 1})
