"""Needs a Redis for tests only: TEST_REDIS_URL=redis://localhost:6390/0. Never use the one in production."""

import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.errors import TooManyRequests, add_app_errors
from logic.auth import _shared
from services.rate_limit import RateLimiter, connect

URL = os.getenv("TEST_REDIS_URL")
needs_redis = pytest.mark.skipif(not URL, reason="TEST_REDIS_URL is not set")


@pytest.fixture
def client():
    with connect(URL) as redis:
        yield redis


@pytest.fixture
def limiter(client):
    prefix = f"test-{uuid.uuid4()}"
    yield RateLimiter(client, prefix)
    for key in client.scan_iter(f"{prefix}:*"):
        client.delete(key)


def blocked(call) -> bool:
    try:
        call()
    except TooManyRequests:
        return True
    return False


@needs_redis
def test_blocks_after_the_limit_and_says_when_to_retry(limiter):
    app = FastAPI()
    add_app_errors(app)

    @app.get("/")
    def route():
        limiter.hit("a", "ana", limit=2, seconds=60)

    http = TestClient(app)
    assert [http.get("/").status_code for _ in range(3)] == [200, 200, 429]
    assert 1 <= int(http.get("/").headers["Retry-After"]) <= 60


@needs_redis
def test_every_key_expires_and_hides_the_user(limiter, client):
    limiter.hit("a", "ana@example.com", limit=1, seconds=60)
    keys = list(client.scan_iter(f"{limiter._prefix}:*"))
    assert len(keys) == 1
    assert b"ana" not in keys[0]
    assert 0 < client.ttl(keys[0]) <= 60


@needs_redis
def test_allows_again_when_the_time_ends(limiter, client):
    limiter.hit("a", "ana", limit=1, seconds=60)
    assert blocked(lambda: limiter.hit("a", "ana", limit=1, seconds=60))
    client.pexpire(limiter._key("a", "ana"), 0)
    assert not blocked(lambda: limiter.hit("a", "ana", limit=1, seconds=60))


@needs_redis
def test_simultaneous_attempts_are_all_counted(limiter):
    with ThreadPoolExecutor(20) as pool:
        results = list(pool.map(lambda _: blocked(lambda: limiter.hit("a", "ana", limit=10, seconds=60)), range(100)))
    assert results.count(False) == 10


@needs_redis
def test_login_blocks_one_user_and_not_the_others_of_the_same_address(limiter):
    for _ in range(_shared.PER_USER_AND_IP):
        _shared.check_attempts(limiter, "login", "ana", "10.0.0.1")
    assert blocked(lambda: _shared.check_attempts(limiter, "login", " ANA ", "10.0.0.1"))
    assert not blocked(lambda: _shared.check_attempts(limiter, "login", "luis", "10.0.0.1"))


@needs_redis
def test_login_blocks_a_user_attacked_from_many_addresses(limiter):
    for number in range(_shared.PER_USER):
        _shared.check_attempts(limiter, "login", "ana", f"10.0.0.{number}")
    assert blocked(lambda: _shared.check_attempts(limiter, "login", "ana", "10.0.1.1"))


@needs_redis
def test_correct_logins_do_not_add_up(limiter):
    for _ in range(_shared.PER_USER + 1):
        _shared.check_attempts(limiter, "login", "ana", "10.0.0.1")
        _shared.clear_attempts(limiter, "login", "ana", "10.0.0.1")


def test_without_redis_the_login_is_allowed_and_does_not_wait():
    limiter = RateLimiter(connect("redis://127.0.0.1:1"), "test")
    start = time.monotonic()
    _shared.check_attempts(limiter, "login", "ana", "10.0.0.1")
    assert time.monotonic() - start < 3
