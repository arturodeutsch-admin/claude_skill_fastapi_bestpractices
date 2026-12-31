"""Swagger: what the API documents about its errors, and when the page is visible."""

from typing import Any

from pydantic import BaseModel


class ErrorDetail(BaseModel):
    detail: str


class FieldError(BaseModel):
    field: str
    message: str


class ValidationDetail(BaseModel):
    detail: list[FieldError]


ERRORS: dict[int, tuple[str, type[BaseModel]]] = {
    401: ("Missing or invalid token", ErrorDetail),
    403: ("No access to the requested data", ErrorDetail),
    404: ("The requested item does not exist", ErrorDetail),
    409: ("The database rejected the operation", ErrorDetail),
    422: ("A field is missing or invalid", ValidationDetail),
    429: ("Too many attempts. See the Retry-After header", ErrorDetail),
    500: ("Unexpected error", ErrorDetail),
    503: ("The database or a service is not available", ErrorDetail),
}


def error_responses(*codes: int) -> dict[int | str, dict[str, Any]]:
    """For responses= in a route. The loader already adds 401, 422 and 500."""
    return {code: {"description": ERRORS[code][0], "model": ERRORS[code][1]} for code in codes}


def docs_urls(enabled: bool) -> dict[str, str | None]:
    """FastAPI(**docs_urls(settings.docs_enabled)). Closing only /docs would leave /openapi.json public."""
    if enabled:
        return {"docs_url": "/docs", "redoc_url": "/redoc", "openapi_url": "/openapi.json"}
    return {"docs_url": None, "redoc_url": None, "openapi_url": None}
