import asyncio
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest

from jobpipeline.ingest.arbeitnow import Arbeitnow
from jobpipeline.ingest.http import FetchError, make_client
from jobpipeline.ingest.remotive import Remotive

pytestmark = pytest.mark.anyio
DATA = Path(__file__).parents[1] / "data"


@pytest.fixture
def sleep(monkeypatch):
    mock = AsyncMock()
    monkeypatch.setattr(asyncio, "sleep", mock)
    return mock


async def fetch(adapter, handler):
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        return await adapter.fetch(client)


def fixture(name):
    return httpx.Response(200, content=(DATA / f"{name}.json").read_bytes())


async def test_client_settings():
    async with make_client() as client:
        assert client.timeout.read == 10
        assert client.headers["user-agent"].startswith("JobPipeline/1.0")


async def test_remotive(sleep):
    def handler(request):
        assert str(request.url) == "https://remotive.com/api/remote-jobs"
        return fixture("remotive_sample")

    source = Remotive()
    result = await fetch(source, handler)
    assert result.complete and result.http_status == 200
    jobs = [source.to_raw(i) for i in result.items[:4]]
    assert jobs[0].external_id == "101" and jobs[0].remote
    assert jobs[0].salary_raw == "USD 70,000"
    assert jobs[1].salary_raw is jobs[1].location_raw is None
    assert jobs[2].tags == ()
    with pytest.raises(ValueError, match="title"):
        source.to_raw(result.items[-1])
    sleep.assert_not_awaited()


async def test_arbeitnow_pages_keep_overlap(sleep):
    pages = []

    def handler(request):
        assert request.url.path == "/api/job-board-api"
        page = request.url.params["page"]
        pages.append(page)
        return fixture("arbeitnow_page" + page)

    source = Arbeitnow()
    result = await fetch(source, handler)
    assert not result.complete and pages == ["1", "2"]
    sleep.assert_awaited_once_with(1)
    jobs = [source.to_raw(i) for i in result.items]
    assert len(jobs) == 6 and jobs[2] == jobs[3]
    assert jobs[0].remote and jobs[0].job_types == ("Vollzeit",)
    assert jobs[0].published_at == 1740819600
    assert not jobs[1].remote


@pytest.mark.parametrize("source", [Arbeitnow(), Remotive()])
@pytest.mark.parametrize("status", [400, 404, 429])
async def test_client_errors_stop_immediately(source, status, sleep):
    with pytest.raises(FetchError) as exc:
        await fetch(source, lambda _: httpx.Response(status))
    assert exc.value.http_status == status
    sleep.assert_not_awaited()


@pytest.mark.parametrize(
    "error",
    [
        httpx.ReadTimeout,
        httpx.ConnectError,
        httpx.ReadError,
        httpx.RemoteProtocolError,
        None,
    ],
)
async def test_remotive_retry_limit(error, sleep):
    calls = []

    def handler(request):
        calls.append(request)
        if error:
            raise error("simulated")
        return httpx.Response(503)

    with pytest.raises(FetchError) as exc:
        await fetch(Remotive(), handler)
    assert exc.value.http_status == (None if error else 503)
    assert len(calls) == 2
    sleep.assert_awaited_once_with(30)


async def test_retry_recovers(sleep):
    responses = iter([httpx.Response(502), fixture("remotive_sample")])
    result = await fetch(Remotive(), lambda _: next(responses))
    assert result.http_status == 200 and len(result.items) == 5
    sleep.assert_awaited_once_with(30)


async def test_second_page_exhausted(sleep):
    def handler(request):
        if request.url.params["page"] == "1":
            return fixture("arbeitnow_page1")
        return httpx.Response(503)

    with pytest.raises(FetchError) as exc:
        await fetch(Arbeitnow(), handler)
    assert exc.value.http_status == 503
    delays = [call.args[0] for call in sleep.await_args_list]
    assert delays[0] == 1
    for actual, base in zip(delays[1:], (1, 2, 4), strict=True):
        assert 0.7 * base <= actual <= 1.3 * base


@pytest.mark.parametrize("body", [b"bad json", b"{}", b'{"jobs":null}'])
async def test_malformed_response_is_not_an_empty_snapshot(body, sleep):
    with pytest.raises(FetchError) as exc:
        await fetch(Remotive(), lambda _: httpx.Response(200, content=body))
    assert exc.value.http_status == 200
    sleep.assert_not_awaited()


@pytest.mark.parametrize("error", [httpx.ReadError, httpx.RemoteProtocolError])
async def test_interrupted_download_recovers(error, sleep):
    class BrokenBody(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'{"jobs": ['
            raise error("simulated broken response")

    responses = iter(
        [httpx.Response(200, stream=BrokenBody()), fixture("remotive_sample")]
    )
    result = await fetch(Remotive(), lambda _: next(responses))
    assert result.http_status == 200 and len(result.items) == 5
    sleep.assert_awaited_once_with(30)
