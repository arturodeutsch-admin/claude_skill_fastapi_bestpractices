"""Adapter: counts attempts in Redis, so that every process shares the count and a restart keeps it."""

import hashlib
import logging

from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from core.errors import TooManyRequests

logger = logging.getLogger(__name__)

# Adds one and sets the expiry in a single step: a key can never be left without an expiry.
HIT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then redis.call('PEXPIRE', KEYS[1], ARGV[1]) end
return {count, redis.call('PTTL', KEYS[1])}
"""


def connect(url: str) -> Redis:
    """Without retries: by default the library retries for about ten seconds, and every login would wait."""
    return Redis.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5, retry=Retry(NoBackoff(), 0))


class RateLimiter:
    def __init__(self, client: Redis, prefix: str) -> None:
        self._client = client
        self._prefix = prefix  # one per project, because several may share the same Redis

    def hit(self, action: str, who: str, *, limit: int, seconds: int) -> None:
        """Count one attempt. Raises TooManyRequests when there are more than the limit."""
        try:
            count, remaining_ms = self._client.eval(HIT, 1, self._key(action, who), seconds * 1000)
        except RedisError as exc:
            # Without Redis the attempt is allowed: otherwise a Redis failure would stop every login.
            logger.error("Rate limit not applied to %s: %s", action, type(exc).__name__)
            return
        if count > limit:
            logger.warning("Rate limit reached: %s", action)
            raise TooManyRequests("Too many attempts. Wait and try again.", max(1, -(-remaining_ms // 1000)))

    def reset(self, action: str, who: str) -> None:
        try:
            self._client.delete(self._key(action, who))
        except RedisError as exc:
            logger.error("Rate limit not cleared for %s: %s", action, type(exc).__name__)

    def _key(self, action: str, who: str) -> str:
        # Hashed: e-mails and IP addresses are not left readable in Redis.
        return f"{self._prefix}:limit:{action}:{hashlib.sha256(who.encode()).hexdigest()}"
