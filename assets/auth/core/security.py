"""Token of the user. The signature is checked here and the session, shared by all the servers, in Redis."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

ALGORITHM = "HS256"
bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class User:
    id: int
    project_ids: frozenset[int]
    session_id: str


class Tokens:
    """The key, issuer and audience must be the same in all the servers."""

    def __init__(self, key: str, issuer: str, audience: str, seconds: int) -> None:
        if len(key.encode()) < 32:
            raise RuntimeError("The signing key must have at least 32 bytes")
        self._key = key
        self._issuer = issuer
        self._audience = audience
        self._seconds = seconds

    def create(self, user_id: int, project_ids: set[int]) -> tuple[str, str]:
        """Token, and ID of the session to save."""
        session_id = uuid.uuid4().hex
        claims = {
            "sub": str(user_id),
            "projects": sorted(project_ids),
            "jti": session_id,
            "iss": self._issuer,
            "aud": self._audience,
            "exp": datetime.now(UTC) + timedelta(seconds=self._seconds),
        }
        return jwt.encode(claims, self._key, algorithm=ALGORITHM), session_id

    def read(self, token: str) -> User:
        """Raises jwt.PyJWTError if the token is not valid."""
        claims = jwt.decode(
            token,
            self._key,
            algorithms=[ALGORITHM],
            issuer=self._issuer,
            audience=self._audience,
            options={"require": ["exp", "sub", "jti", "iss", "aud"]},
        )
        return User(int(claims["sub"]), frozenset(claims.get("projects", [])), claims["jti"])


# "def": Redis blocks for a moment, and FastAPI runs "def" dependencies in separate threads.
def require_user(
    request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> User:
    """main.py leaves Tokens and Sessions in app.state, so that core/ does not import services/."""
    denied = HTTPException(401, "Missing or invalid token", headers={"WWW-Authenticate": "Bearer"})
    if credentials is None:
        raise denied
    try:
        user = request.app.state.tokens.read(credentials.credentials)
    except (jwt.PyJWTError, ValueError):
        raise denied from None
    if not request.app.state.sessions.is_active(user.session_id):
        raise denied
    return user
