import logging

from pydantic import SecretStr

from jobpipeline.config import settings
from jobpipeline.diagnostics import log_failure


def test_detailed_traceback_redacts_credentials(monkeypatch, caplog):
    monkeypatch.setattr(settings, "db_password", SecretStr("secret/phrase"))
    try:
        raise KeyError("invalid field, secret/phrase, secret%2Fphrase")
    except KeyError as exc:
        log_failure(logging.getLogger(__name__), "source=fixture run_id=1", exc)
    assert "Traceback" in caplog.text
    assert "KeyError" in caplog.text
    assert "invalid field" in caplog.text
    assert "source=fixture run_id=1" in caplog.text
    assert "secret/phrase" not in caplog.text
    assert "secret%2Fphrase" not in caplog.text
