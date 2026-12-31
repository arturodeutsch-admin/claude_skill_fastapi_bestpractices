# Practices for real projects

Contents: [Rate limits](#rate-limits) · [Sessions](#sessions-and-logout) · [Passwords](#passwords) · [Several databases](#several-databases) · [Stored procedures](#stored-procedures) · [HTTP codes](#http-codes) · [Request ID](#request-id) · [Audit log](#audit-log) · [Error tracking](#error-tracking) · [Database health](#database-health) · [Read cache](#read-cache) · [Languages](#messages-in-several-languages) · [Startup](#startup)

Each one solves a specific need. Do not add them all by default: the user chooses in the menu of [features.md](features.md).

## Rate limits

**Login and recovery codes: inside the API.** Use `assets/optional/rate_limiting/`. It counts in Redis, because a count in memory is lost on restart and each process has its own.

- Create one client when the application starts, with `connect(url)`. The default client retries for about ten seconds when Redis is down.
- Call `check_attempts` before looking at the password or code, and `clear_attempts` after a correct one. A limit that no route calls protects nothing: test it through the route.
- Limit by user and address together, by user, and by address. The limit by address must be high, because many devices may share one.
- Answer 429 with `Retry-After`, and the same message whether the user exists or not.
- Take the address from `request.client.host` in the route and pass it to `logic/`. Behind a proxy, start uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy address>`. Do not read `X-Forwarded-For` directly: the client can invent it.
- If Redis fails, attempts are allowed and an error is logged. Watch for that error. A project that prefers to stop logins must decide it on purpose.

**General limits: in the proxy**, before the request reaches Python. An example for Nginx, to adjust after looking at the real traffic:

```nginx
# In http { }
limit_req_zone $binary_remote_addr zone=api:10m rate=50r/s;

# In server { }
client_max_body_size 5m;
location / {
    limit_req zone=api burst=200 nodelay;
    limit_req_status 429;
    proxy_read_timeout 60s;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_pass http://127.0.0.1:8000;
}
```

**DDoS: outside the server.** When the traffic reaches the API, it has already used the connection. It needs a service such as Cloudflare or the protection of the hosting provider. Never say that a rate limit protects from DDoS.

## Sessions and logout

A JWT is valid until it expires. If users must be able to log out, or an administrator must be able to close a session, keep the active sessions in a shared store such as Redis, with an expiry.

- Validate the session **in one dependency** (`require_user`), never with code copied into each route. It checks the signature, that the session is active and the client, and returns the user.
- Create and validate the token with the same `iss` and `aud`, and test both functions together.
- Use an ID inside the token (`jti`) as the key of the session, not the whole token: whoever reads the keys could use it.
- A list of closed tokens in the memory of the process is lost on each restart and does not work with several processes.

## Passwords

To move from MD5 to bcrypt or Argon2 without resetting every password, do it at login: verify with the old format, and if it is correct save the new hash. The new format is recognised by its prefix.

- **First find every system that reads the same column.** A procedure or another API that compares MD5 stops working for each user who is migrated.
- bcrypt only uses 72 bytes: limit the length, or use Argon2.
- Set a date to end the old format.
- Recovery codes: generate them with `secrets`, keep only their hash, expire them in minutes, accept them once and limit the attempts. Answer the same whether the e-mail exists or not.

## Several databases

When each client or project has its own database:

- Get its name from the main database, never from the request.
- Check first that the user of the token has access to that client and project.
- Accept only names with letters, numbers and underscores.
- Keep one `Database` per name and create it under a lock. Add up the connections of all the pools: ten databases with 30 connections each may be 300.
- If the database cannot be found, fail. Do not use the main one instead.
- Give the cached names an expiry, so a change does not need a restart.

## Stored procedures

The clients in `assets/databases/` already follow the first three. See [databases.md](databases.md).

- Some SQL Server procedures print messages or update rows before returning data: advance to the first result that has columns.
- Read all the results to the end: an error after the first one is only reported there.
- With SQLAlchemy use `pool_pre_ping` and `pool_recycle`, so that connections closed by the server are not used.
- Map English API names to the names of the procedure in `logic/`, in one place.
- To accept old field names during a change, use `validation_alias=AliasChoices("user_id", "userId")`, and document only the new one.

## HTTP codes

In new routes the HTTP code tells the truth. `logic/` raises an error from `core/errors.py`, and only `core/` knows its code:

| Situation | Code |
|---|---|
| Correct, or a list without results | 200 |
| Missing or invalid token | 401 |
| No access to that client or project | 403 |
| The requested item does not exist | 404 |
| The procedure rejected the operation | 409 |
| Invalid field | 422 |
| Too many attempts | 429 |
| Database or service unavailable | 503 |

Existing routes that answer 200 with an error code keep doing so until their clients are confirmed. Document each code with `error_responses`, as [swagger.md](swagger.md) explains.

## Request ID

Give each request an ID, write it in every line of the log and return it to the client in the `X-Request-ID` header. Support can then find a request from what the user reports. Use a header instead of rewriting the body: rewriting it breaks downloads and long responses.

## Audit log

To search requests by user, route or date, save them in a table, outside of the request:

- Put the record in a queue in memory, and let a separate task write it, so that the client does not wait.
- **Limit the queue**, and count what is discarded when it is full. Without a limit, a failure of the log database uses up the memory.
- Write what remains when the application stops.
- Mask at every level of the JSON, not only the first one, and hide the whole value: the first three characters of a password are already a clue.
- Never save the `Authorization` header. Save the user ID.
- Set how long the records are kept.

## Error tracking

Send unexpected errors to a service such as Rollbar or Sentry through an adapter in `services/`. If the service fails, the API must continue: catch the error, use a short timeout and write it once in the log. After a failure, try again later instead of turning it off until the next restart. Send no passwords, tokens, request bodies or local variables.

For Rollbar, use `assets/optional/rollbar/` and connect it in `main.py`:

```python
tracker = ErrorTracker(settings.rollbar_token, settings.environment, settings.version)
add_app_errors(app, report=tracker.report)
```

Only unexpected errors are sent, not those of `core/errors.py`.

## Database health

A background task checks the database every minute and keeps the result. Routes can then answer 503 at once instead of making each user wait for the timeout. Run the check in a thread if the driver blocks, and give it a short timeout.

## Read cache

Only for lists that change little and are read a lot, after measuring. To keep a copy of a query in Redis:

- Stop if the query returns nothing, or far fewer rows than usual: it is safer to keep the previous copy than to empty it.
- Delete rows that no longer exist, or users will keep permissions they have lost.
- Compare values already converted to text, because Redis stores everything as text. `"1"` may be a number or a true/false value: convert with the Pydantic model.
- Find keys through an index, not with `KEYS`, which stops Redis while it searches.

## Messages in several languages

Keep the texts in a table or file, by code and language, with a default language. Load them at startup or keep them in memory with an expiry. `logic/` uses the code of the message, not the text. Return the code as well, so that clients do not depend on the wording.

## Startup

- Check that every required setting exists, and name the missing ones without showing values.
- Do not give a password a default value in the code.
- `.env.example` has only names and sample values. Check that `.env` and any copy of it are ignored by git.
