# Login, sessions and attempts

Required in every API with a login. Sessions and failed logins are kept **in Redis**, never in the memory of the process: a user can log in to one server and the load balancer can send the next request to another. An API that only receives tokens issued by another system does not need this file, only its own `require_user`.

Contents: [What each file does](#what-each-file-does) · [Setup](#setup) · [Login and logout](#login-and-logout) · [If Redis fails](#if-redis-fails) · [Several servers](#several-servers) · [An API already in use](#an-api-already-in-use)

## What each file does

Copy `assets/auth/` into the project. Its folders match. Packages: `redis`, `pyjwt`.

| File | Does |
|---|---|
| `services/redis_store.py` | One connection with short timeouts. If Redis fails, it returns a default and logs an error |
| `services/sessions.py` | Opens, checks and closes sessions |
| `services/rate_limit.py` | Counts attempts, in one atomic step that always sets an expiry |
| `core/security.py` | Creates and reads the token. `require_user` checks the signature and then the session |
| `logic/auth/_shared.py` | Limits by user and address, by user, and by address |
| `tests/test_auth.py` | Two servers sharing a session, the limits, and Redis down |

## Setup

`REDIS_URL` is a required setting, stored as `SecretStr`. In `.env.example`, without a real value:

```bash
# Required. The same Redis in all the servers. rediss:// uses TLS
# Write the symbols of the password as %XX: @ is %40, : is %3A, / is %2F, # is %23, % is %25
REDIS_URL=redis://:PASSWORD@HOST:6379/0
```

In `main.py`, before loading the routes:

```python
store = RedisStore(connect(settings.redis_url.get_secret_value()), prefix="loans-api")
app.state.tokens = Tokens(settings.jwt_key.get_secret_value(), settings.jwt_issuer, settings.jwt_audience, SESSION_SECONDS)
app.state.sessions = Sessions(store, SESSION_SECONDS)
app.state.limiter = RateLimiter(store)
```

Call `store.check()` in the `lifespan` function. A missing setting or a wrong password stops the start. A Redis that is down does not.

Run the tests with `TEST_REDIS_URL` pointing to a Redis for tests only.

## Login and logout

The use case, in `logic/auth/login.py`:

```python
def login(db, tokens, sessions, limiter, *, username: str, password: str, address: str) -> dict:
    _shared.check_attempts(limiter, "login", username, address)  # before looking at the password
    user = find_user(db, username, password)
    if user is None:
        raise InvalidLogin("Wrong user or password")  # the same message if the user does not exist
    _shared.clear_attempts(limiter, "login", username, address)
    token, session_id = tokens.create(user["id"], user["project_ids"])
    sessions.start(session_id, user["id"])
    return {"token": token}
```

- `find_user` is the project's own, and `InvalidLogin` is an `AppError` with status 401.
- The route is public (`PUBLIC = True`). It passes `request.app.state.tokens`, `sessions` and `limiter`, and `request.client.host` as the address.
- Add its URL to `LOGINS` in `test_swagger.py`, and the file to `PUBLIC_ROUTES` in `test_route_files.py`.
- **Logout** calls `sessions.end(user.session_id)`. If it returns `False`, Redis did not answer and the session is still open: answer 503 instead of saying that it was closed.
- The key of the session is the ID inside the token (`jti`), not the whole token: whoever reads the keys could use it.
- Check the session **only in `require_user`**, never with code copied into each route.
- Limit recovery codes in the same way.
- Test the limit through the route: one that no route calls protects nothing.

## If Redis fails

The API keeps working. This is on purpose: otherwise a Redis failure would stop every user.

| | With Redis | Without Redis |
|---|---|---|
| Token | Signature, expiry and session | Signature and expiry |
| Attempts | Limited | Not limited |
| Logout | Closes the session in all the servers | Answers 503 |

- After a failure Redis is not asked again for five seconds, so requests do not wait for each timeout.
- **Create an alert** for the text `Redis does not answer` in the log. Until it is fixed, passwords can be guessed without a limit and closed sessions work again.
- Users who log in during the failure must do it again when Redis is back, because their session was not saved. All users must if Redis loses its data.
- A project that prefers to reject everyone while Redis is down must decide it on purpose: use `False` as the default in `is_active`.

## Several servers

- The same `REDIS_URL`, signing key, issuer and audience in all of them. Otherwise a token from one server fails in another. Different values in each environment.
- Redis with a password, and reachable only from the servers.
- Behind a proxy, start uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy address>`, and make the proxy send `X-Forwarded-For`. Otherwise all the clients share one address, and its limit. Do not read that header directly: the client can invent it.
- Count, sessions and any other state that all must share go in Redis. Logs and local files stay in each server.

## An API already in use

- Tokens issued before the change have no session, so everyone must log in once. Update all the servers together, when nobody is working.
- Clients must go to the login screen on any 401, even if their token has not expired. Write it down for whoever maintains them.
- Keep the response format of the existing logins. If errors use 200, the message of the limit does too.
