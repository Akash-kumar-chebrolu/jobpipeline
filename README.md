# JobPipeline
[![JobPipeline CI](https://github.com/Akash-kumar-chebrolu/jobpipeline/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Akash-kumar-chebrolu/jobpipeline/actions/workflows/ci.yml)
 JobPipeline is a backend-focused platform designed to automate job listing ingestion, search, filtering, and personal job application tracking.

 The project focuses on reliable database operations, asynchronous programming, automated testing, and scalable backend architecture.

 Currently under active development, with the foundational backend infrastructure implemented.


## Technology Stack

- **Core & API:** Python, FastAPI, Uvicorn (ASGI server)
- **Database & Persistence:** PostgreSQL, SQLAlchemy 2.0(async Core & connection pooling), `asyncpg` (async driver)
- **Configuration & Tooling:** Pydantic Settings (env validation), `pytest` (automated testing), `uv` (dependency management)


    
## Implemented Features (M0)

- **Health & Lifecycle:** Application liveness and database health endpoints, paired with application lifespan and connection-pool resource management
- **Database & Configuration:** Asynchronous PostgreSQL connectivity via SQLAlchemy and `asyncpg` using environment-based settings with Pydantic Settings
- **Resilience & Testing:** HTTP `503` handling on database errors, verified database failure and recovery behavior, and automated integration/mocked endpoint tests with `pytest`




## Prerequisites

- Python (currently developed and tested on Python 3.15.0)
- PostgreSQL
- Git
- uv


## Project Structure

```text
jobpipeline/
├── tests/
│   ├── test_health.py
│   └── test_database.py
├── .env.example
├── .gitignore
├── check_db.py
├── check_sqlalchemy.py
├── config.py
├── database.py
├── main.py
├── requirements.txt
└── README.md 
```
## Installation

1. Clone the repository and navigate into the project root:

   **Bash**
```Bash 
    git clone https://github.com/Akash-kumar-chebrolu/jobpipeline.git
    cd jobpipeline
```
 2. Create and activate a virtual environment, then install dependencies using `uv`:
  
    **Windows (PowerShell):**
   ```PowerShell
     uv venv
     .\.venv\Scripts\Activate.ps1
     uv pip install -r requirements.txt
```
  **macOS/Linux (Bash):**
  ```bash
    uv venv
    source .venv/bin/activate
    uv pip install -r requirements.txt
``` 
## Database Setup

   The `/health/db` endpoint requires a running PostgreSQL instance with a dedicated application database and non-superuser role.

1. **Install and start PostgreSQL** (developed and tested using PostgreSQL 18.6) on your machine and confirm the service is running.

2. **Create the database, role, and permissions** by connecting to `psql` as the `postgres` superuser and running:
  
   **SQL**:
```sql
  CREATE DATABASE jobpipeline;
  
  CREATE USER jobpipeline_app;

  \password jobpipeline_app

  GRANT CONNECT ON DATABASE jobpipeline TO jobpipeline_app;

  \c jobpipeline

  GRANT USAGE, CREATE ON SCHEMA public TO jobpipeline_app;
  ```
## Configuration

This project uses Pydantic Settings to load and validate database configuration from environment variables and a local `.env` file. The database connection URL is constructed programmatically using SQLAlchemy

An `.env.example` template is provided without sensitive credentials. Actual credentials must never be committed to version control.

1. Copy `.env.example` to create your local `.env` file:
  
   **Windows (PowerShell):**
   ```powershell
   Copy-Item .env.example .env
   ```
   **macOS / Linux(Bash):**
   ```Bash 
    cp .env.example .env
    ```
Open `.env` and update the placeholder values with your local PostgreSQL connection details before starting the server or running tests.    


## Running the Application

Ensure your virtual environment is activated and `.env` is configured, then start the FastAPI server with `uvicorn`:

   **Bash**:
   ```Bash
    python -m uvicorn main:app --reload
```

Once running, the API is available locally at http://127.0.0.1:8000 (with interactive API documentation at http://127.0.0.1:8000/docs).
 
## API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Verifies application liveness |
| `GET` | `/health/db` | Verifies PostgreSQL connectivity |
| `GET` | `/docs` | Interactive Swagger UI API documentation |
| `GET` | `/redoc` | Alternative ReDoc API documentation |
## Testing

Ensure PostgreSQL is running and the local `.env` file is configured before executing the complete test suite.

```bash
python -m pytest -v
```

The test suite currently covers:

| Test | Description |
| --- | --- |
| `test_health` | Application liveness |
| `test_database_health` | Real PostgreSQL connectivity |
| `test_database_unavailable` | Simulated database connection failure |
| `test_unexpected_database_response` | Simulated unexpected database query result |

The project uses real integration tests and mocked endpoint tests to verify application behaviour under both normal and failure conditions.

Uvicorn does not need to be running when executing the automated tests.

## Live Deployment

JobPipeline is deployed on Render with a Neon PostgreSQL database.

- [Application Health](https://jobpipeline-rrpj.onrender.com/health)
- [Database Health](https://jobpipeline-rrpj.onrender.com/health/db)
- [Interactive API Documentation](https://jobpipeline-rrpj.onrender.com/docs)

The application is hosted on a free instance, so the initial
request may experience a cold-start delay.