"""Adapter: sends unexpected errors to Rollbar. A failure of Rollbar never stops the API."""

import logging

import rollbar

logger = logging.getLogger(__name__)


class ErrorTracker:
    def __init__(self, token: str, environment: str, version: str) -> None:
        rollbar.init(
            token,
            environment,
            code_version=version,
            timeout=3,
            # Local variables may contain passwords, tokens or personal data.
            locals={"enabled": False},
        )

    def report(self, exc: Exception) -> None:
        try:
            rollbar.report_exc_info((type(exc), exc, exc.__traceback__))
        except Exception as failure:
            logger.warning("Error not sent to Rollbar: %s", type(failure).__name__)
