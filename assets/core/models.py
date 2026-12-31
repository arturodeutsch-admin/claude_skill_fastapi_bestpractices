"""Base for the request models of new routes, and the format of their errors."""

from typing import Annotated

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StringConstraints

# 96-bit RFID code: 24 hexadecimal characters. Adjust if longer codes are used.
Epc = Annotated[str, StringConstraints(pattern=r"^[0-9A-Fa-f]{24}$", to_upper=True)]


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def add_validation_errors(app: FastAPI) -> None:
    """HTTP 422 with the field and the reason, without the value received."""

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        detail = [{"field": ".".join(map(str, e["loc"])), "message": e["msg"]} for e in exc.errors()]
        return JSONResponse({"detail": detail}, status_code=422)
