# Database decisions

- Keep the existing identity columns and revision ffdfbd7c15b5. A new baseline would lose continuity with the migrated development database.
- Use jobpipeline_dev for development and jobpipeline_test for tests. The older jobpipeline database is empty and remains untouched.
- The migration owner creates objects. A separate app role can change rows, with no access to Alembic bookkeeping. Run the grant script as the same owner so default privileges apply to future tables.
- Tests use NullPool because TestClient can create separate event loops. Closing each connection prevents a later loop from borrowing a connection bound to the previous one. Production retains pooling.
- SQLAlchemy checks pooled connections before use so it can replace connections closed while the database was idle.
- Use `uvicorn jobpipeline.main:app --host 0.0.0.0 --port $PORT` on Render. The root `main.py` is temporary until Render switches to this command.
## Search and ingestion schema

- New tables use bigint identity keys like the original tables. UUIDs would add a second key convention without a distributed ID requirement.
- A listing is unique within its source. Raw JSON snapshots also include the payload hash in their unique key, so a changed snapshot can be retained without storing identical repeats.
- Tags use a PostgreSQL text array with a GIN index. A join table would be useful if tags acquired their own metadata. For now, a listing owns its tags.
- PostgreSQL stores the weighted search vector on each write. The GIN index can then find matching words without parsing every description on each read. The active-only index orders ties by descending ID.
- Plan to prune raw snapshots after 30 days to limit Neon storage. Indefinite retention would keep accumulating old versions. Cleanup is implemented in the maintenance command. GitHub Actions runs maintenance on Sundays at 03:45 UTC.
- GitHub Actions schedules imports at 02:15 and 14:15 UTC. An in-process scheduler could miss runs when Render sleeps or run more than once across workers.
- Revision ba33ada92e13 targets an empty initial schema. Populated baselines need a separate backfill for company keys, publication times and hashes. Rollback removes source seeds and refuses to discard jobs, companies or import history.

## Feed adapters

- Both sources return a common immutable RawJob. Keep dates and descriptions in source form until validation, so conversion rules can be tested independently.
- Treat only Remotive as a full snapshot. Arbeitnow pages can overlap and omit older jobs. Preserve overlapping rows until the storage phase can count and deduplicate them.
- Reject invalid response envelopes instead of interpreting them as empty snapshots. Invalid individual items remain available for rejection counting.
- Keep real downloads local. Synthetic fixtures make retry tests deterministic and avoid publishing listing content.

## Normalization

- Convert publication times to UTC before hashing, so equivalent timestamps produce one digest. Preserve salary text verbatim and keep tag order after removing duplicates.
- Strip untrusted markup with nh3 and derive searchable text from the result. Ignore script, style and iframe contents. Preserve inline word boundaries and separate paragraphs.
- Treat conflicting job types as unknown. Use exact case-insensitive matches to avoid inferring a type from ambiguous descriptions.
- Apply all retention rules in one transaction. Each cutoff uses a strict comparison so rows exactly on the boundary survive.

## Import transactions

- A dedicated PostgreSQL connection holds the advisory lock across all selected sources. The CLI releases it even when an import fails.
- Commit the attempt and live fetch timestamp before HTTP. A failed fetch consumes the interval. Offline file runs leave the live timestamp alone.
- Write snapshots, companies, listings and final counts in one transaction. A failure rolls these changes back and records the failure separately. Detailed tracebacks go to operator logs with configured credentials redacted. The persisted error stays a short summary.
- For completed imports, items seen = inserted + updated + unchanged + rejected + duplicates. Repeated valid external IDs within one fetch are counted separately from unchanged database rows; the first valid occurrence wins. Duplicate counts are derived for completed runs only, so failed attempts do not appear to have duplicates.
- Only a complete, nonempty snapshot without rejected items can deactivate absent jobs. This protects existing listings when a feed unexpectedly returns no items.

## Repeat imports

- Match company names by collapsed whitespace and Unicode case folding. Retain the first display spelling for each key.
- PostgreSQL checks the source and external ID together. A conflict updates only when the normalized content hash differs. Creation and first-seen timestamps remain intact.
- RETURNING reports changed rows. The PostgreSQL-specific xmax check distinguishes inserts from conflict updates in this statement. Tests exercise both paths on PostgreSQL 18. Unchanged IDs are refreshed separately.

## Website and API

- Server-rendered HTML keeps the filters, pagination and listing pages usable without scripts. The public API and website share the same query builder.
- Order by publication time and ID together. A second sort key handles ties and allows the next query to resume at a precise boundary.
- The public API omits raw HTML, private applications and database errors. Request IDs appear in response headers and structured application logs.
- Argon2id verifies the single owner password. Itsdangerous signs the Starlette session cookie and python-multipart handles forms. A random CSRF token protects each POST.
- Lock the application row before checking transitions. Save the new state and history event in one transaction. A nullable listing reference retains application history after job removal.
- Use a temporary PostgreSQL table for benchmark data to avoid affecting test fixtures or production listings.
