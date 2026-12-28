import asyncio

import httpx

from .base import FetchResult, RawJob, optional, require_item, required, strings
from .http import fetch_page


class Arbeitnow:
    code = "arbeitnow"
    envelope = "data"
    id_field = "slug"
    complete = False
    retry_delays = (1.0, 2.0, 4.0)

    async def fetch(self, client: httpx.AsyncClient) -> FetchResult:
        items = []
        for page in (1, 2):
            if page == 2:
                await asyncio.sleep(1)
            batch, status = await fetch_page(
                client,
                f"https://www.arbeitnow.com/api/job-board-api?page={page}",
                "data",
                self.retry_delays,
                jitter=True,
            )
            items.extend(batch)
        # Two pages cannot establish that an older listing disappeared.
        return FetchResult(items, self.complete, status)

    def to_raw(self, item: object) -> RawJob:
        data = require_item(item)
        created = data.get("created_at")
        if type(created) is not int:
            raise ValueError("Expected created_at in Unix seconds")
        return RawJob(
            external_id=required(data, "slug"),
            company_name=required(data, "company_name"),
            title=required(data, "title"),
            url=required(data, "url"),
            published_at=created,
            remote=data.get("remote") is True,
            description=optional(data.get("description")) or "",
            tags=strings(data.get("tags")),
            job_types=strings(data.get("job_types")),
            location_raw=optional(data.get("location")),
        )
