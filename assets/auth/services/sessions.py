"""Sessions in Redis: a user who logs in to one server is accepted by all of them."""

from services.redis_store import RedisStore


class Sessions:
    def __init__(self, store: RedisStore, seconds: int) -> None:
        self._store = store
        self._seconds = seconds  # the same time as the token

    def start(self, session_id: str, user_id: int) -> None:
        """If Redis does not answer, the login continues: the user logs in again when it is back."""
        self._store.run(lambda redis: redis.set(self._key(session_id), user_id, ex=self._seconds), None)

    def is_active(self, session_id: str) -> bool:
        """If Redis does not answer, the signature and expiry of the token are enough."""
        return self._store.run(lambda redis: bool(redis.exists(self._key(session_id))), True)

    def end(self, session_id: str) -> bool:
        """False if Redis does not answer: the session is still open, so do not tell the user that it was closed."""
        return self._store.run(lambda redis: redis.delete(self._key(session_id)) >= 0, False)

    def _key(self, session_id: str) -> str:
        return f"{self._store.prefix}:session:{session_id}"
