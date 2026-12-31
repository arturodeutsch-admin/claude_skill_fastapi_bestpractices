"""Errors that logic/ may raise. It does not know about HTTP: the status is decided here."""

import logging
from collections.abc import Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


class AppError(Exception):
    """The message is shown to the client: never include database or system details."""

    status = 400
    headers: dict[str, str] | None = None


class NotAllowed(AppError):
    status = 403


class NotFound(AppError):
    status = 404


class Conflict(AppError):
    """The procedure rejected the operation with a controlled error."""

    status = 409


class TooManyRequests(AppError):
    status = 429

    def __init__(self, message: str, retry_after: int) -> None:
        super().__init__(message)
        self.headers = {"Retry-After": str(retry_after)}


class ServiceUnavailable(AppError):
    """The database or an external service did not give a usable answer."""

    status = 503


def add_app_errors(app: FastAPI, report: Callable[[Exception], None] | None = None) -> None:
    """report receives the unexpected errors, for example to send them to an error tracking service."""

    @app.exception_handler(AppError)
    async def failed(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=exc.status, headers=exc.headers)

    # "def": it runs in a separate thread, so a slow report does not stop other requests.
    @app.exception_handler(Exception)
    def unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.error("Unexpected error in %s %s", request.method, request.url.path, exc_info=exc)
        if report:
            report(exc)
        return JSONResponse({"detail": "Internal server error"}, status_code=500)
