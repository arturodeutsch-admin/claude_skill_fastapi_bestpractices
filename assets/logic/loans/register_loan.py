"""Use case: record the loan or return of items."""

from collections.abc import Collection

from core.errors import Conflict, NotAllowed, ServiceUnavailable
from database.client import Database

TIMEOUT_SECONDS = 30


def register_loan(
    db: Database,
    *,
    user_id: int,
    allowed_projects: Collection[int],
    project_id: int,
    operation: str,
    rfids: list[str],
) -> dict:
    if project_id not in allowed_projects:
        raise NotAllowed("You do not have access to this project")
    rows = db.call(
        "loans.register_loan",  # schema and name of the real procedure or function
        {"user_id": user_id, "project_id": project_id, "operation": operation, "rfid_list": ",".join(rfids)},
        timeout=TIMEOUT_SECONDS,
    )
    if not rows:
        raise ServiceUnavailable("The database did not return a result")
    if rows[0]["code"] < 0:
        raise Conflict(rows[0]["message"])
    return {"code": rows[0]["code"], "message": rows[0]["message"]}
