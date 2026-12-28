# Database decisions

- Keep the existing identity columns and revision ffdfbd7c15b5. A new baseline would lose continuity with the migrated development database.
- Use jobpipeline_dev for development and jobpipeline_test for tests. The older jobpipeline database is empty and remains untouched.
- The migration owner creates objects. A separate app role can change rows, with no access to Alembic bookkeeping. Run the grant script as the same owner so default privileges apply to future tables.
- Tests use NullPool because TestClient can create separate event loops. Closing each connection prevents a later loop from borrowing a connection bound to the previous one. Production retains pooling.
- Keep the root main.py import until Render has successfully switched to jobpipeline.main:app.
