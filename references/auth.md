# Login, sessions and attempts

Required in every API with a login. Sessions and failed logins are kept **in Redis**, never in the memory of the process: a user can log in to one server and the load balancer can send the next request to another. An API that only receives tokens issued by another system does not need this file, only its own `require_user`.

Contents: [What each file does](#what-each-file-does) · [Setup](#setup) · [Login and logout](#login-and-logout) · [Blocking failed logins](#blocking-failed-logins) · [If Redis fails](#if-redis-fails) · [Several servers](#several-servers) · [An API already in use](#an-api-already-in-use)

## What each file does

Copy `assets/auth/` into the project. Its folders match. Packages: `redis`, `pyjwt`.

| File | Does |
|---|---|
| `services/redis_store.py` | One connection with short timeouts. If Redis fails, it returns a default and logs an error |
| `services/sessions.py` | Opens, checks and closes sessions |
| `services/rate_limit.py` | Counts an attempt in several limits, in one atomic step that always sets an expiry |
| `core/security.py` | Creates and reads the token. `require_user` checks the signature and then the session |
| `logic/auth/_shared.py` | Limits by user and address, by user, and by address |
| `tests/test_auth.py` | Two servers sharing a session, the limits, and Redis down |

## Setup

`REDIS_URL` is a required setting, stored as `SecretStr`. `LOGIN_LOCK_MINUTES` is a number, 15 by default and at least 1. Write both in `.env.example`, without real passwords, and in the `.env` of each environment:

```bash
# Required. The same Redis in all the servers. rediss:// uses TLS
# Write the symbols of the password as %XX: @ is %40, : is %3A, / is %2F, # is %23, % is %25
REDIS_URL=redis://:PASSWORD@HOST:6379/0

# Minutes until the failed logins are forgotten, from the first one. The same in all the servers
LOGIN_LOCK_MINUTES=15
```

In `main.py`, before loading the routes:

```python
store = RedisStore(connect(settings.redis_url.get_secret_value()), prefix="loans-api")
app.state.tokens = Tokens(settings.jwt_key.get_secret_value(), settings.jwt_issuer, settings.jwt_audience, SESSION_SECONDS)
app.state.sessions = Sessions(store, SESSION_SECONDS)
app.state.limiter = RateLimiter(store, settings.login_lock_minutes)
```

Call `store.check()` in the `lifespan` function. A missing setting or a wrong password stops the start. A Redis that is down does not.

Run the tests with `TEST_REDIS_URL` pointing to a Redis for tests only.

## Login and logout

The use case, in `logic/auth/login.py`:

```python
def login(db, tokens, sessions, limiter, *, username: str, password: str, address: str) -> dict:
    with _shared.attempt(limiter, "login", username, address) as attempt:  # counts before looking at the password
        user = find_user(db, username, password)
        if user is None:
            raise InvalidLogin("Wrong user or password")  # the same message if the user does not exist
        attempt.succeeded()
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
- Test the limit through the route: one that no route calls protects nothing.

## Blocking failed logins

Three counts, all with the same time, `LOGIN_LOCK_MINUTES` (15 by default). A change applies to the new counts: those already in Redis keep their time.

| Count | Limit | Stops | A correct login |
|---|---|---|---|
| User and address | 10 | Many passwords for one user | Clears it |
| User | 50 | The same, from many addresses | Clears it |
| Address | 100 | One password tried with many users | Does not clear it |

- **Count every failed login, whether the user or the password is wrong.** Do not tell the client which one it was.
- **Do not count by the 401 code.** A 401 is usually an expired token or a closed session, so a whole office could be blocked after a deployment. And some APIs answer 200 when the login fails. Count in the use case, where the result is known.
- **Count before checking the password**, in one atomic step. If it is counted afterwards, many attempts at the same moment all pass.
- **Give back what is not a failure:** a correct login, or a failure of the database. For a controlled answer that is neither, such as a device that is not allowed, call `attempt.ignore()`. If nothing is called, it counts as a failure.
- **The address is not cleared by a correct login.** Otherwise, whoever has one valid user could clear it and go on with the others.
- **Recovery codes use the same function**, with another action. A value that the client sends, such as a device ID, can change in each attempt: the address is what limits them.
- **A blocked attempt is not counted**, so the block always ends. Sessions that are already open keep working.
- **Choose the limit of the address with real data.** All the devices of a warehouse may share one. Create an alert for `Rate limit reached: address`, and put the numbers in the settings if they change between environments.
- **Behind a proxy the API must see the real address**, as explained in [Several servers](#several-servers). Otherwise all the clients are one, and 100 failures among all of them block every login.
- Many correct logins of one user from one address at the same instant can reach the limit of 10 for a moment. It matters only if many devices share a user.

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
- Keep the response format of the existing logins. If errors use 200, the message of the limit does too: catch `TooManyRequests` in that login.
- If the limit counts after checking the password, or only by user, replace it with the one of [Blocking failed logins](#blocking-failed-logins).
