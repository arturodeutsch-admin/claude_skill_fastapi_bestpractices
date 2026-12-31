"""POST /loans/register"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from core.docs import error_responses
from core.models import Epc, StrictRequest
from core.security import User, require_user
from database.client import Database, get_database
from logic.loans import register_loan as use_case

# A public route would need: PUBLIC = True
router = APIRouter()


class Request(StrictRequest):
    project_id: int = Field(gt=0, description="Project", examples=[1])
    operation: Literal["loan", "return"] = Field(description="Loan or return")
    rfids: list[Epc] = Field(
        min_length=1, max_length=5000, description="RFID codes", examples=[["000000000000000000000001"]]
    )


class Response(BaseModel):
    code: int
    message: str


# "def", not "async def": the database driver blocks, and FastAPI runs "def" routes in separate threads.
@router.post(
    "/register",
    response_model=Response,
    summary="Records a loan or a return",
    responses=error_responses(403, 409, 503),
)
def register_loan(
    body: Request,
    user: Annotated[User, Depends(require_user)],
    db: Annotated[Database, Depends(get_database)],
) -> dict:
    # The user comes from the token, never from the body
    return use_case.register_loan(db, user_id=user.id, allowed_projects=user.project_ids, **body.model_dump())
