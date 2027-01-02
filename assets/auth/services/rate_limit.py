"""Counts attempts in Redis, so that every server shares the count and a restart keeps it."""

import hashlib
import logging

from core.errors import TooManyRequests
from services.redis_store import RedisStore

logger = logging.getLogger(__name__)

# In one step, so that many attempts at once cannot all pass. Answers which limit was reached, or 0 if it was counted.
# A blocked attempt is not counted, so the block always ends. A key is never left without an expiry.
COUNT = """
for i, key in ipairs(KEYS) do
  if tonumber(redis.call('GET', key) or 0) >= tonumber(ARGV[i + 1]) then return {i, redis.call('PTTL', key)} end
end
for _, key in ipairs(KEYS) do
  if redis.call('INCR', key) == 1 then redis.call('PEXPIRE', key, ARGV[1]) end
end
return {0, 0}
"""
# The key may have expired in the meantime: it is not created again.
GIVE_BACK = """
for _, key in ipairs(KEYS) do
  local count = tonumber(redis.call('GET', key) or 0)
  if count > 1 then redis.call('DECR', key) elseif count == 1 then redis.call('DEL', key) end
end
return 0
"""


class RateLimiter:
    def __init__(self, store: RedisStore, lock_minutes: int = 15) -> None:
        """lock_minutes: until the attempts are forgotten, from the first one."""
        if lock_minutes < 1:
            raise ValueError("LOGIN_LOCK_MINUTES must be 1 or more")
        self._store = store
        self._milliseconds = lock_minutes * 60_000

    def count(self, limits: dict[tuple[str, str], int]) -> bool:
        """Count one attempt in all the limits, or in none if one was reached: then it raises TooManyRequests.

        Each limit is {(name, who): attempts allowed}. The result is False if Redis did not answer. The attempt is
        allowed: otherwise a Redis failure would stop every login.
        """
        names = list(limits)
        keys = [self._key(*name) for name in names]
        answer = self._store.run(
            lambda redis: redis.eval(COUNT, len(keys), *keys, self._milliseconds, *limits.values()), None
        )
        if answer is None:
            return False
        reached, remaining_ms = answer
        if reached:
            logger.warning("Rate limit reached: %s", names[reached - 1][0])
            raise TooManyRequests("Too many attempts. Wait and try again.", max(1, -(-remaining_ms // 1000)))
        return True

    def give_back(self, *names: tuple[str, str]) -> None:
        """Remove one attempt that should not count."""
        keys = [self._key(*name) for name in names]
        self._store.run(lambda redis: redis.eval(GIVE_BACK, len(keys), *keys), None)

    def reset(self, *names: tuple[str, str]) -> None:
        self._store.run(lambda redis: redis.delete(*(self._key(*name) for name in names)), None)

    def _key(self, name: str, who: str) -> str:
        # Hashed: e-mails and IP addresses are not left readable in Redis.
        return f"{self._store.prefix}:limit:{name}:{hashlib.sha256(who.encode('utf-8', 'replace')).hexdigest()}"
