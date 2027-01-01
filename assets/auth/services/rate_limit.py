"""Counts attempts in Redis, so that every server shares the count and a restart keeps it."""

import hashlib
import logging

from core.errors import TooManyRequests
from services.redis_store import RedisStore

logger = logging.getLogger(__name__)

# Adds one and sets the expiry in a single step: a key can never be left without an expiry.
HIT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then redis.call('PEXPIRE', KEYS[1], ARGV[1]) end
return {count, redis.call('PTTL', KEYS[1])}
"""


class RateLimiter:
    def __init__(self, store: RedisStore) -> None:
        self._store = store

    def hit(self, action: str, who: str, *, limit: int, seconds: int) -> None:
        """Count one attempt. Raises TooManyRequests when there are more than the limit.

        Without Redis the attempt is allowed: otherwise a Redis failure would stop every login.
        """
        key = self._key(action, who)
        count, remaining_ms = self._store.run(lambda redis: redis.eval(HIT, 1, key, seconds * 1000), (0, 0))
        if count > limit:
            logger.warning("Rate limit reached: %s", action)
            raise TooManyRequests("Too many attempts. Wait and try again.", max(1, -(-remaining_ms // 1000)))

    def reset(self, action: str, who: str) -> None:
        self._store.run(lambda redis: redis.delete(self._key(action, who)), None)

    def _key(self, action: str, who: str) -> str:
        # Hashed: e-mails and IP addresses are not left readable in Redis.
        return f"{self._store.prefix}:limit:{action}:{hashlib.sha256(who.encode()).hexdigest()}"
