import argparse
import asyncio
import logging
import sys
from pathlib import Path
from time import monotonic

from jobpipeline.config import settings
from jobpipeline.db import engine
from jobpipeline.diagnostics import log_failure
from jobpipeline.repositories.runs import ingestion_lock

from .arbeitnow import Arbeitnow
from .http import make_client
from .remotive import Remotive
from .runner import run_source

logger = logging.getLogger(__name__)

SOURCES = {adapter.code: adapter for adapter in (Remotive(), Arbeitnow())}


def parse_args(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", choices=[*SOURCES, "all"], required=True)
    parser.add_argument("--from-file", type=Path)
    args = parser.parse_args(argv)
    if args.from_file and (
        args.source == "all"
        or settings.environment.strip().lower() in {"prod", "production"}
    ):
        parser.error("File imports require a single source outside production")
    return args


async def main(args):
    selected = (
        list(SOURCES.values()) if args.source == "all" else [SOURCES[args.source]]
    )
    failed = False
    try:
        async with ingestion_lock() as locked:
            if not locked:
                print("another run is in progress")
                return 0
            async with make_client() as client:
                for adapter in selected:
                    start = monotonic()
                    run = await run_source(adapter, client, args.from_file)
                    duration = int((monotonic() - start) * 1000)
                    print(
                        f"source={adapter.code} status={run.status} seen={run.items_seen} "
                        f"inserted={run.inserted} updated={run.updated} unchanged={run.unchanged} "
                        f"rejected={run.rejected} duplicates={run.duplicates} duration_ms={duration}"
                    )
                    if run.status == "failed":
                        failed = True
                        print(run.error_message, file=sys.stderr)
        return int(failed)
    except Exception as exc:
        log_failure(logger, "Ingestion unavailable", exc)
        return 1
    finally:
        await engine.dispose()


if __name__ == "__main__":
    sys.exit(asyncio.run(main(parse_args())))
