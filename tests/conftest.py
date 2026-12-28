import os

import pytest
from pydantic_settings import BaseSettings, SettingsConfigDict

os.environ.update(DB_NAME="jobpipeline_test", ENVIRONMENT="test")


class TestTarget(BaseSettings):
    db_host: str
    db_name: str
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


target = TestTarget()
if (
    target.db_host not in {"127.0.0.1", "localhost"}
    or target.db_name != "jobpipeline_test"
):
    raise pytest.UsageError("Tests require a local jobpipeline_test database")


@pytest.fixture
def anyio_backend():
    return "asyncio"
