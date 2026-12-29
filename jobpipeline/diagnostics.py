"""Keep detailed diagnostics in operator logs, not public responses."""

import logging
import traceback
from urllib.parse import quote, quote_plus

from jobpipeline.config import settings


def log_failure(logger: logging.Logger, context: str, exc: BaseException) -> None:
    details = "".join(traceback.format_exception(exc))
    # GitHub masks registered secrets, but Render and local logs need their own
    # protection. Do not include SQL parameters or known credentials.
    redactions = set()
    for secret in (
        settings.db_password,
        settings.db_migration_password,
        settings.tracker_password_hash,
        settings.session_secret,
    ):
        if secret:
            value = secret.get_secret_value()
            if value:
                redactions.update((value, quote(value, safe=""), quote_plus(value)))
    for value in sorted(redactions, key=len, reverse=True):
        details = details.replace(value, "[REDACTED]")
    logger.error("%s\n%s", context, details.rstrip())
