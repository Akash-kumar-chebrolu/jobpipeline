# Deployment and local databases

## Local setup

Install Python 3.15, uv and PostgreSQL 18 with psql on PATH. From PowerShell, run the following once on a fresh local server. Skip any roles and databases already created. The role commands prompt for new passwords.

```powershell
createuser -h 127.0.0.1 -U postgres --pwprompt jobpipeline_migrator
createuser -h 127.0.0.1 -U postgres --pwprompt jobpipeline_app
createdb -h 127.0.0.1 -U postgres -O jobpipeline_migrator jobpipeline_dev
createdb -h 127.0.0.1 -U postgres -O jobpipeline_migrator jobpipeline_test
```

Follow the README to install dependencies and copy .env.example. Set DB_PASSWORD to the local app password. Before starting the app run the following in a separate PowerShell window in the repo. Use the migration role password when psql prompts.

```powershell
$env:DB_HOST = "127.0.0.1"
$env:DB_PORT = "5432"
$env:DB_MIGRATION_USER = "jobpipeline_migrator"
$env:DB_MIGRATION_PASSWORD = [Net.NetworkCredential]::new("", (Read-Host "Migration password" -AsSecureString)).Password
foreach ($db in "jobpipeline_dev","jobpipeline_test") {
    $env:DB_NAME = $db
    .\.venv\Scripts\python -m alembic upgrade head
    if ($LASTEXITCODE) { throw "Migration failed" }
    psql -X -h 127.0.0.1 -U jobpipeline_migrator -d $db -v app_role=jobpipeline_app -f scripts/grant_app_role.sql
    if ($LASTEXITCODE) { throw "Grant failed" }
}
exit
```

## Neon

The deployed database is already migrated. For a new deployment select the intended branch and database in Neon, then copy the direct hostname from Connect with pooling off. Use a fresh PowerShell window for owner credentials. Never save them in this repository or the service environment.

```powershell
$env:DB_HOST = Read-Host "Direct Neon host"
if ($env:DB_HOST -match "-pooler") { throw "Use a direct host" }
$env:DB_NAME = Read-Host "Database"
$env:DB_PORT = "5432"
$env:DB_SSL = "true"
$env:DB_USER = Read-Host "Database owner"
$env:DB_PASSWORD = [Net.NetworkCredential]::new("", (Read-Host "Owner password" -AsSecureString)).Password
$env:DB_MIGRATION_USER = $env:DB_USER
$env:DB_MIGRATION_PASSWORD = $env:DB_PASSWORD
.\.venv\Scripts\python -m alembic upgrade head
.\.venv\Scripts\python -m alembic current
```

For a fresh database only, use Neon SQL Editor as owner to run `CREATE ROLE jobpipeline_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;`. Set its password interactively with psql's `\password` command. Skip role creation and password changes on an existing deployment. Grant schema and table access as the migration owner.

```powershell
$env:PGSSLMODE = "require"
$env:PGPASSWORD = $env:DB_PASSWORD
psql -X -h $env:DB_HOST -U $env:DB_USER -d $env:DB_NAME -c "\password jobpipeline_app"
psql -X -h $env:DB_HOST -U $env:DB_USER -d $env:DB_NAME -v app_role=jobpipeline_app -f scripts/grant_app_role.sql
exit
```

## Render and Actions

1. In Render, open the web service, then Settings → Build & Deploy. Use `pip install -r requirements.txt` and `uvicorn jobpipeline.main:app --host 0.0.0.0 --port $PORT`. The root `main.py` is temporary until Render switches to the package entry point. Use /health for the health check.
2. In Environment, set DB_HOST, DB_NAME, DB_PORT (5432), DB_USER and DB_PASSWORD for the restricted login. Set DB_SSL=true and ENVIRONMENT=prod. Save and deploy. See [Render's FastAPI guide](https://render.com/docs/deploy-fastapi).
3. In GitHub Settings → Secrets and variables → Actions, set DB_HOST (direct), DB_NAME, DB_USER and DB_PASSWORD for the restricted login. The workflow supplies the port and TLS setting. Open Actions → Import jobs → Run workflow on main.
4. Check /health, /health/db, /docs, /api/v1/jobs?limit=1 and /api/v1/stats/ingestion. Check source links from a listing. A repeat attempt inside six hours should be skipped.
5. Imports are scheduled at 02:15 and 14:15 UTC. Weekly maintenance runs Sunday at 03:45 UTC. Scheduling can be delayed. [GitHub can disable schedules](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows) after 60 days of inactivity in a public repository.

## Private tracker

The tracker is disabled without an Argon2id hash and a session secret of at least 32 characters. Generate both locally, save the outputs separately as TRACKER_PASSWORD_HASH and SESSION_SECRET in Render, then redeploy. Generate and save a unique random password of at least 32 characters in your password manager before hashing it. The public login has no attempt limit; do not use a memorable or reused password. Never paste the raw password or Neon owner connection string into chat, source control, logs or Render. Only the Argon2id hash and the separate session signing secret belong in Render. Rotate both values together to invalidate existing sessions; verify the new login after redeployment. If an owner credential was exposed, identify the correct Neon project, branch and owner role before resetting it, then update any authorized migration clients that depend on it. The restricted application role is separate.

```powershell
.\.venv\Scripts\python -c "import getpass, secrets; from argon2 import PasswordHasher; print(PasswordHasher().hash(getpass.getpass())); print(secrets.token_urlsafe(48))"
```

Use HTTPS for /tracker/login. Signed cookies expire after eight hours. The site stores the job title and company alongside the application, so history survives listing cleanup.
