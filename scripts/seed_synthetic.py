"""Run with python -m scripts.seed_synthetic. Only a transaction-local copy is populated."""

import asyncio

from sqlalchemy import text

from jobpipeline.config import settings
from jobpipeline.db import engine


async def main():
    if (
        settings.db_host not in ("localhost", "127.0.0.1")
        or settings.db_name != "jobpipeline_test"
        or settings.environment == "prod"
    ):
        raise SystemExit("Requires local jobpipeline_test")
    async with engine.connect() as conn:
        try:
            if not await conn.scalar(
                text(
                    "SELECT inet_server_addr() IN ('127.0.0.1','::1') AND current_database()='jobpipeline_test'"
                )
            ):
                raise SystemExit("Unexpected database server")
            await conn.execute(
                text(
                    "CREATE TEMP TABLE bench_jobs (LIKE public.jobs INCLUDING DEFAULTS INCLUDING GENERATED INCLUDING IDENTITY) ON COMMIT DROP"
                )
            )
            await conn.execute(
                text("""
    INSERT INTO bench_jobs(company_id,source_id,external_id,title,remote,url,published_at,content_hash,tags)
    SELECT n%100,1,n::text,CASE WHEN n%100=0 THEN 'Python engineer' ELSE 'Developer' END,true,
    'https://example.org',timestamptz '2025-01-01' + n * interval '1 second',repeat('a',64),ARRAY['sql']
    FROM generate_series(1,100000) AS n
   """)
            )
            print(
                "Synthetic jobs",
                await conn.scalar(text("SELECT count(*) FROM bench_jobs")),
            )
            for stage in ("before", "after"):
                if stage == "after":
                    await conn.execute(
                        text(
                            "CREATE INDEX ON bench_jobs (published_at DESC,id DESC) WHERE is_active"
                        )
                    )
                    await conn.execute(
                        text("CREATE INDEX ON bench_jobs USING gin(search_vector)")
                    )
                await conn.execute(text("ANALYZE bench_jobs"))
                for name, query in {
                    "offset": "WHERE is_active ORDER BY published_at DESC,id DESC LIMIT 20 OFFSET 90000",
                    "keyset": "WHERE is_active AND (published_at,id)<(timestamptz '2025-01-01'+10001*interval '1 second',10001) ORDER BY published_at DESC,id DESC LIMIT 20",
                    "search": "WHERE search_vector @@ websearch_to_tsquery('english','python')",
                }.items():
                    print(stage, name)
                    plan = await conn.exec_driver_sql(
                        "EXPLAIN (ANALYZE, BUFFERS) SELECT id FROM bench_jobs " + query
                    )
                    print("\n".join(plan.scalars()))
        finally:
            await conn.rollback()
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
