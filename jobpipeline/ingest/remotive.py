import httpx

from .base import FetchResult, RawJob, optional, require_item, required, strings
from .http import fetch_page


class Remotive:
    code = "remotive"
    envelope = "jobs"
    id_field = "id"
    complete = True
    retry_delays = (30.0,)

    async def fetch(self, client: httpx.AsyncClient) -> FetchResult:
        items, status = await fetch_page(
            client, "https://remotive.com/api/remote-jobs", "jobs", self.retry_delays
        )
        return FetchResult(items, self.complete, status)

    def to_raw(self, item: object) -> RawJob:
        data = require_item(item)
        identifier = data.get("id")
        external_id = (
            str(identifier) if type(identifier) is int else required(data, "id")
        )
        kind = optional(data.get("job_type"))
        return RawJob(
            external_id=external_id,
            company_name=required(data, "company_name"),
            title=required(data, "title"),
            url=required(data, "url"),
            published_at=required(data, "publication_date"),
            remote=True,
            description=optional(data.get("description")) or "",
            tags=strings(data.get("tags")),
            job_types=(kind,) if kind else (),
            category=optional(data.get("category")),
            location_raw=optional(data.get("candidate_required_location")),
            salary_raw=optional(data.get("salary")),
        )
