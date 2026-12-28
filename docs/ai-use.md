# AI assistance

Codex inspected the existing schema and Git history, reorganized the FastAPI package, and prepared configuration, role grants, tests, CI and documentation. It checked the migration on an isolated PostgreSQL instance and ran the health tests against the local test database.

For Phase 2, Codex reviewed the Alembic draft, corrected column renames and rollback operations, and added source seeds and schema tests. It exercised both migration directions locally.

Codex wrote the two feed adapters, generated synthetic listings and tested HTTP behavior offline. It checked the saved Remotive file locally. Arbeitnow was tested with synthetic data only.

Codex implemented validation, description sanitization, hashing and maintenance. It wrote five company-key cases that now run in the default suite.

Codex built the import CLI, run tracking, repositories and offline tests. At the author's request, Codex also completed company normalization, the jobs upsert, duplicate detection and salary-change tests. Two local imports per source verified repeat behavior using a saved Remotive response and synthetic Arbeitnow pages.

## Release phases

- Phase 5. Codex implemented the server-rendered pages and inspected the desktop site and a 390-pixel view. The first home page check exposed an incompatible query-string helper, fixed before release.
- Phase 6. Codex identified the database using the active Render connection, applied the Alembic SQL and role grants, configured encrypted workflow secrets and dispatched the first live import.
- Phase 7. Codex exercised feed failures, retention, overlap and partial snapshots. The sanitizer tests caught iframe fallback text surviving cleanup.
- Phase 8. Codex implemented the typed API and tested filter combinations, cursor ties, error responses and request IDs.
- Phase 9. Codex updated the README, deployment notes and interview questions based on the implemented features.
- Phase 10. Codex built the private tracker and verified authentication, CSRF, illegal transitions and transactional history.
- Phase 11. Codex measured local query plans on a temporary table. These timings do not describe production traffic.
