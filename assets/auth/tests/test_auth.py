"""Login, sessions and limits. The tests with Redis need one for tests only:

TEST_REDIS_URL=redis://localhost:6390/0. Never use the one in production.
"""

import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from redis.exceptions import AuthenticationError

from core.errors import AppError, ServiceUnavailable, TooManyRequests, add_app_errors
from core.security import Tokens, User, require_user
from logic.auth import _shared
from services.rate_limit import RateLimiter
from services.redis_store import RedisStore, connect
from services.sessions import Sessions

URL = os.getenv("TEST_REDIS_URL")
needs_redis = pytest.mark.skipif(not URL, reason="TEST_REDIS_URL is not set")
KEY = "only-for-tests-only-for-tests-only-for-tests"


@pytest.fixture
def client():
    with connect(URL) as redis:
        yield redis


@pytest.fixture
def store(client):
    store = RedisStore(client, f"test-{uuid.uuid4()}")
    yield store
    for key in client.scan_iter(f"{store.prefix}:*"):
        client.delete(key)


@pytest.fixture
def limiter(store):
    return RateLimiter(store)


@pytest.fixture
def without_redis():
    return RedisStore(connect("redis://127.0.0.1:1"), "test")


def server(store: RedisStore, key: str = KEY) -> TestClient:
    """One server. Two of them share only Redis and the settings."""
    app = FastAPI()
    app.state.tokens = Tokens(key, "issuer", "audience", 60)
    app.state.sessions = Sessions(store, 60)

    @app.get("/")
    def route(user: Annotated[User, Depends(require_user)]):
        return user.id

    return TestClient(app)


def log_in(http: TestClient) -> tuple[dict[str, str], str]:
    token, session_id = http.app.state.tokens.create(7, {1})
    http.app.state.sessions.start(session_id, 7)
    return {"Authorization": f"Bearer {token}"}, session_id


def blocked(call) -> bool:
    try:
        call()
    except TooManyRequests:
        return True
    return False


def try_login(limiter, user="ana", address="10.0.0.1", result="failed") -> None:
    with _shared.attempt(limiter, "login", user, address) as attempt:
        attempt.result = result


@needs_redis
def test_blocks_after_the_limit_and_says_when_to_retry(limiter):
    app = FastAPI()
    add_app_errors(app)

    @app.get("/")
    def route():
        limiter.count({("a", "ana"): 2})

    http = TestClient(app)
    assert [http.get("/").status_code for _ in range(3)] == [200, 200, 429]
    assert 1 <= int(http.get("/").headers["Retry-After"]) <= 900


@needs_redis
def test_every_key_expires_and_hides_the_user(limiter, client):
    with _shared.attempt(limiter, "login", "ana@example.com", "10.0.0.1"):
        keys = list(client.scan_iter(f"{limiter._store.prefix}:*"))
        assert len(keys) == 3
        for key in keys:
            assert b"ana" not in key and b"10.0" not in key
            assert 0 < client.ttl(key) <= 15 * 60
            client.delete(key)  # as if it had expired while the password was checked
    with pytest.raises(ValueError), _shared.attempt(limiter, "login", "luis", "10.0.0.2"):
        client.delete(*client.scan_iter(f"{limiter._store.prefix}:*"))
        raise ValueError("database down")
    assert not list(client.scan_iter(f"{limiter._store.prefix}:*"))  # not created again without an expiry


@needs_redis
def test_allows_again_when_the_time_ends(limiter, client):
    limits = {("a", "ana"): 1}
    limiter.count(limits)
    assert blocked(lambda: limiter.count(limits))
    client.pexpire(limiter._key("a", "ana"), 0)
    assert not blocked(lambda: limiter.count(limits))


@needs_redis
def test_the_time_can_be_changed(store, client):
    limiter = RateLimiter(store, lock_minutes=2)
    limiter.count({("a", "ana"): 1})
    assert 60 < client.ttl(limiter._key("a", "ana")) <= 120
    with pytest.raises(ValueError, match="LOGIN_LOCK_MINUTES"):
        RateLimiter(store, lock_minutes=0)


@needs_redis
def test_many_attempts_at_once_do_not_pass(limiter):
    def slow(_):
        with _shared.attempt(limiter, "login", "ana", "10.0.0.1"):
            time.sleep(0.3)

    with ThreadPoolExecutor(60) as pool:
        results = list(pool.map(lambda number: blocked(lambda: slow(number)), range(60)))
    assert results.count(False) == _shared.PER_USER_AND_ADDRESS


@needs_redis
def test_login_blocks_one_user_and_not_the_others_of_the_same_address(limiter):
    for _ in range(_shared.PER_USER_AND_ADDRESS):
        try_login(limiter)
    assert blocked(lambda: try_login(limiter, " ANA "))
    assert not blocked(lambda: try_login(limiter, "luis"))


@needs_redis
def test_login_blocks_a_user_attacked_from_many_addresses(limiter):
    for number in range(_shared.PER_USER):
        try_login(limiter, address=f"10.0.0.{number}")
    assert blocked(lambda: try_login(limiter, address="10.0.1.1"))


@needs_redis
def test_login_blocks_an_address_that_tries_many_users(limiter):
    for number in range(_shared.PER_ADDRESS):
        try_login(limiter, f"user{number}")
    assert blocked(lambda: try_login(limiter, "other"))
    with pytest.raises(TooManyRequests), _shared.attempt(limiter, "recovery", "other", "10.0.0.1"):
        pass  # codes and logins share the count of the address
    assert not blocked(lambda: try_login(limiter, "other", "10.0.0.2"))


@needs_redis
def test_correct_logins_do_not_add_up_nor_clear_the_address(limiter):
    for _ in range(_shared.PER_ADDRESS + 1):
        try_login(limiter, result="succeeded")
    for number in range(_shared.PER_ADDRESS):
        try_login(limiter, f"user{number}")
        if number < _shared.PER_ADDRESS - 1:
            try_login(limiter, result="succeeded")
    assert blocked(lambda: try_login(limiter, result="succeeded"))


@needs_redis
@pytest.mark.parametrize(
    ("error", "counts"), [(AppError("wrong"), True), (ServiceUnavailable("down"), False), (ValueError("bug"), False)]
)
def test_only_a_wrong_password_counts(limiter, client, error, counts):
    with pytest.raises(type(error)), _shared.attempt(limiter, "login", "ana", "10.0.0.1"):
        raise error
    try_login(limiter, "luis", result="ignored")
    assert len(list(client.scan_iter(f"{limiter._store.prefix}:*"))) == (3 if counts else 0)


def test_an_ipv6_client_is_its_whole_network():
    assert _shared._network("2001:db8:1:2::1") == _shared._network("2001:db8:1:2:ffff::9")
    assert _shared._network("2001:db8:1:2::1") != _shared._network("2001:db8:1:3::1")
    assert _shared._network("::ffff:10.0.0.1") == _shared._network("10.0.0.1") == "10.0.0.1"


@needs_redis
def test_a_login_in_one_server_is_valid_in_the_others(client, store):
    one, other = server(store), server(RedisStore(client, store.prefix))
    headers, session_id = log_in(one)
    assert other.get("/", headers=headers).json() == 7
    assert 0 < client.ttl(f"{store.prefix}:session:{session_id}") <= 60
    assert one.app.state.sessions.end(session_id)
    assert other.get("/", headers=headers).status_code == 401


@needs_redis
def test_a_token_without_session_or_with_another_key_is_rejected(store):
    http = server(store)
    token, _ = http.app.state.tokens.create(7, {1})
    assert http.get("/", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    headers, _ = log_in(server(store, key="another-key-another-key-another-key-another"))
    assert http.get("/", headers=headers).status_code == 401
    assert http.get("/").status_code == 401


def test_without_redis_the_api_keeps_working(without_redis, caplog):
    http = server(without_redis)
    start = time.monotonic()
    headers, session_id = log_in(http)
    limiter = RateLimiter(without_redis)
    for _ in range(_shared.PER_USER + 1):
        try_login(limiter)
    assert http.get("/", headers=headers).json() == 7
    assert http.get("/", headers={"Authorization": headers["Authorization"][:-4] + "AAAA"}).status_code == 401
    assert http.app.state.sessions.end(session_id) is False
    assert time.monotonic() - start < 3
    assert caplog.text.count("Redis does not answer") == 1  # and it is not asked again for a few seconds


def test_it_is_asked_again_after_the_pause(without_redis, monkeypatch):
    calls = []
    assert without_redis.run(lambda redis: redis.get("x"), "default") == "default"
    without_redis._paused_until = 0
    assert without_redis.run(lambda redis: calls.append(1) or "answer", "default") == "answer"
    assert calls == [1]


def test_startup(without_redis, monkeypatch):
    without_redis.check()  # a Redis that is down does not stop the API

    def rejected():
        raise AuthenticationError("secret")

    monkeypatch.setattr(without_redis._client, "ping", rejected)
    with pytest.raises(RuntimeError) as error:
        without_redis.check()
    assert "REDIS_URL" in str(error.value) and "secret" not in str(error.value)
    with pytest.raises(RuntimeError) as error:
        connect("redis://:a#b/c@localhost:6379/0")
    assert "a#b" not in str(error.value)
