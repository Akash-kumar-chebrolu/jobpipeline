import json
import logging
from datetime import UTC, datetime, timedelta
from itertools import batched
from pathlib import Path

import httpx

from jobpipeline.db import Session
from jobpipeline.diagnostics import log_failure
from jobpipeline.models import IngestRun
from jobpipeline.repositories import companies, jobs, runs

from .base import Adapter, FetchResult
from .http import FetchError, unpack
from .normalize import content_hash, normalize_company_key, normalize_job

logger = logging.getLogger(__name__)


def read_file(adapter: Adapter, path: Path) -> FetchResult:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    return FetchResult(unpack(data, adapter.envelope), adapter.complete, None)


def prepare(adapter, items, run):
    payloads = []
    records = {}
    rejected = duplicates = 0
    for item in items:
        identifier = item.get(adapter.id_field) if isinstance(item, dict) else None
        external = str(identifier).strip() if type(identifier) in (str, int) else ""
        try:
            if external:
                if "\\u0000" in json.dumps(item):
                    raise ValueError("Unsupported NUL in JSON")
                payloads.append(
                    dict(
                        run_id=run.id,
                        source_id=run.source_id,
                        external_id=external,
                        payload=item,
                        payload_hash=content_hash(item),
                    )
                )
            row = normalize_job(adapter.code, adapter.to_raw(item))
            if row["external_id"] in records:
                duplicates += 1
            else:
                records[row["external_id"]] = row
        except ValueError as exc:
            rejected += 1
            logger.warning("Rejected %s id=%r: %s", adapter.code, external[:80], exc)
    return payloads, records, rejected, duplicates


async def store(session, result, run, payloads, records):
    await runs.save_payloads(session, payloads)
    names = {}
    for row in records.values():
        display = row.pop("company_name")
        key = normalize_company_key(display)
        names.setdefault(key, display)
        row["company_key"] = key
    ids = await companies.resolve(session, names)
    for row in records.values():
        row["company_id"] = ids[row.pop("company_key")]
        row["source_id"] = run.source_id
    changed = {}
    for batch in batched(records.values(), 500):
        changed.update(await jobs.upsert(session, list(batch)))
    run.inserted = sum(changed.values())
    run.updated = len(changed) - run.inserted
    unchanged = records.keys() - changed.keys()
    run.unchanged = len(unchanged)
    run.status = "partial" if run.rejected else "success"
    await jobs.refresh(
        session,
        run.source_id,
        unchanged,
        list(records),
        result.complete and not run.rejected,
    )
    if run.status == "success":
        run.watermark = max((r["published_at"] for r in records.values()), default=None)
    run.finished_at = datetime.now(UTC)


async def run_source(
    adapter: Adapter,
    client: httpx.AsyncClient,
    path: Path | None = None,
    *,
    sessions=Session,
) -> IngestRun:
    now = datetime.now(UTC)
    # Persist the attempt before waiting for HTTP. A failure still consumes the interval.
    async with sessions.begin() as session:
        source = await runs.get_source(session, adapter.code)
        run = IngestRun(source_id=source.id)
        session.add(run)
        recent = (
            source.last_fetched_at
            and source.last_fetched_at + timedelta(seconds=source.min_fetch_interval_s)
            > now
        )
        if not source.enabled or (path is None and recent):
            run.status = "skipped"
            run.finished_at = now
        elif path is None:
            source.last_fetched_at = now
    if run.status == "skipped":
        return run
    run_id = run.id
    status = None
    seen = rejected = 0
    try:
        result = read_file(adapter, path) if path else await adapter.fetch(client)
        status = result.http_status
        seen = len(result.items)
        payloads, records, rejected, duplicates = prepare(adapter, result.items, run)
        if seen != len(records) + rejected + duplicates:
            raise RuntimeError("Ingestion input counts do not reconcile")
        async with sessions.begin() as session:
            run = await session.get(IngestRun, run_id)
            run.http_status = status
            run.items_seen = seen
            run.rejected = rejected
            await store(session, result, run, payloads, records)
        return run
    except FetchError as exc:
        status = exc.http_status
        message = str(exc)
        log_failure(
            logger, f"Ingestion failed source={adapter.code} run_id={run_id}", exc
        )
    except Exception as exc:
        log_failure(
            logger, f"Ingestion failed source={adapter.code} run_id={run_id}", exc
        )
        # Keep the persisted/public-facing summary free of sensitive details.
        message = f"Ingestion failed ({type(exc).__name__})"
    async with sessions.begin() as session:
        run = await session.get(IngestRun, run_id)
        run.status = "failed"
        run.items_seen = seen
        run.rejected = rejected
        run.http_status = status
        run.error_message = message[:500]
        run.finished_at = datetime.now(UTC)
    return run
