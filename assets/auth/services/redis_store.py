"""Connection to Redis, shared by all the servers. If it fails, the API keeps working."""

import logging
import time
from collections.abc import Callable

from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import AuthenticationError, RedisError
from redis.retry import Retry

logger = logging.getLogger(__name__)

PAUSE_SECONDS = 5  # after a failure, so that each request does not wait for a Redis that does not answer


def connect(url: str) -> Redis:
    """Without retries: by default the library retries for about ten seconds, and every request would wait."""
    try:
        return Redis.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5, retry=Retry(NoBackoff(), 0))
    except ValueError:
        # The original error may show part of the password
        raise RuntimeError("REDIS_URL is not valid. Write the symbols of the password as %XX") from None


class RedisStore:
    def __init__(self, client: Redis, prefix: str) -> None:
        self._client = client
        self.prefix = prefix  # one per project, because several may share the same Redis
        self._paused_until = 0.0

    def run[T](self, command: Callable[[Redis], T], default: T) -> T:
        """Result of the command, or the default if Redis does not answer."""
        if time.monotonic() < self._paused_until:
            return default
        try:
            return command(self._client)
        except RedisError as exc:
            self._paused_until = time.monotonic() + PAUSE_SECONDS
            logger.error("Redis does not answer, sessions and login limits are not checked: %s", type(exc).__name__)
            return default

    def check(self) -> None:
        """Call it at startup. A wrong password stops the API. A Redis that is down does not."""
        try:
            self._client.ping()
        except AuthenticationError:
            raise RuntimeError("Redis rejected the user or password of REDIS_URL") from None
        except RedisError as exc:
            logger.error("Redis does not answer at startup: %s", type(exc).__name__)
