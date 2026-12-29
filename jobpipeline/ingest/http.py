import asyncio
from random import uniform

import httpx

USER_AGENT = "JobPipeline/1.0 (+https://github.com/Akash-kumar-chebrolu/jobpipeline)"


def make_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=10, headers={"User-Agent": USER_AGENT})


class FetchError(Exception):
    def __init__(self, message: str, http_status: int | None = None):
        super().__init__(message)
        self.http_status = http_status


def unpack(payload: object, key: str, status: int | None = None) -> list[object]:
    if not isinstance(payload, dict) or not isinstance(payload.get(key), list):
        raise FetchError(f"Expected a {key} list", status)
    return payload[key]


async def fetch_page(
    client: httpx.AsyncClient,
    url: str,
    key: str,
    delays: tuple[float, ...],
    *,
    jitter: bool = False,
) -> tuple[list[object], int]:
    for attempt in range(len(delays) + 1):
        try:
            response = await client.get(url)
        except (
            httpx.TimeoutException,
            httpx.NetworkError,
            httpx.RemoteProtocolError,
        ) as exc:
            # A GET is safe to retry after an interrupted body or connection.
            failure = FetchError(f"Feed transport failed ({type(exc).__name__})")
            failure.__cause__ = exc
        else:
            status = response.status_code
            if response.is_success:
                try:
                    payload = response.json()
                except ValueError:
                    raise FetchError("Invalid feed JSON", status) from None
                return unpack(payload, key, status), status
            failure = FetchError(f"Feed returned HTTP {status}", status)
            if not response.is_server_error:
                raise failure
        if attempt == len(delays):
            raise failure
        delay = delays[attempt]
        await asyncio.sleep(delay * uniform(0.7, 1.3) if jitter else delay)
    raise AssertionError("Unreachable retry state")
