# Project review

Author: Arturo Deutsch

For a full audit with an HTML report, start in [audit.md](audit.md). This is its checklist.

## How to review

1. Read the code, settings and deployment files. Ask about the size, the clients and what cannot change, if it matters for the result.
2. Run the existing tests and linter. Confirm the important findings by running the app with simulated services.
3. For each finding give: file and line, what can happen, how it was confirmed, the fix, whether clients would notice, and the relative effort.
4. Separate what was tested, what was only read and what could not be checked, such as stored procedures or the proxy.
5. Order by real risk. Say also what is right and should stay as it is.

Never write passwords, keys or personal data in the report.

## What to look at

**Routes and structure**
- One route per file, own models, no imports between routes.
- No SQL in `routes/`, no HTTP in `logic/`, no business rules in `services/` or `database/`.
- `async def` routes that call blocking drivers.
- A loader that hides files that fail to load.
- No circular dependencies between folders.
- Blank routes that were never finished, and areas that `main.py` does not load.
- Settings in one place, with no addresses, e-mails or passwords in the code.

**Access**
- Which routes are public, and does any of them write, send e-mail or use a device?
- Is the user, client and project of the body checked against the token?
- Is there a limit of attempts for login and recovery codes? Does a route really call it, and is the count shared by all the processes?
- Does the limit stop one password tried with many users, many attempts at the same moment, and codes with a new device ID each time? Does an expired token count as a failure by mistake?
- Is there a maximum request size?
- Are sessions and failed logins in Redis, or in the memory of one process? Does a login in one server work in another?
- Is the session checked in one place, or copied in each route? Does logout work after a restart?
- Passwords with Argon2 or bcrypt, not MD5.
- Signing key of at least 32 random bytes, different in each environment.
- Swagger and `/openapi.json` closed to the public in production.
- Swagger shows a summary, the fields and the real errors of each route, without real data in the examples.

**Data entry and errors**
- Maximum size of the request, texts and lists.
- Invalid values rejected in routes that write.
- Errors without database messages, table names or answers from other services.

**Database**
- Values always sent as parameters. Connections reused and closed.
- Columns read by name. Timeouts according to each operation.
- A repeated request does not record the operation twice.
- Development does not use the production database.

**Resilience**
- Timeouts in every external call. No automatic retries when writing.
- The health check answers even if the database is slow, and another one checks the database.
- Long reports run outside of the request.
- What happens during a restart or if the server fails.
- What happens if Redis fails: the API keeps working, does not wait for each timeout, and someone finds out.

**Logs and monitoring**
- Each request has an ID, user, result code and duration.
- Failures that return HTTP 200 can be told apart.
- No passwords, tokens or personal data, at any level of the JSON. Files rotate and are deleted. Queues have a limit.
- Alerts when the API is down, slow or failing.

**Deployment**
- No copies of `.env` in git, nor passwords as default values in the code.
- Exact package versions, the same in every environment.
- Tests, linter and vulnerability scan on every pull request.
- The process, and the pm2 that starts it, run as a restricted user without login, not as root. See [deployment.md](deployment.md).
- That user cannot change the code, use `sudo` or `docker`, or read other projects. Only it and the administrators can read `.env`.
- Tagged versions and a written way to go back.

**Tests**
- Each route: valid, invalid, no token, empty result and database error.
- A test with the list of public routes, so a new one is always a decision.

## Size matters

Recommend for the real load. An API with a few requests at a time needs clear code, access rules and alerts, not more infrastructure. Before suggesting workers, queues or caches, measure, and check that nothing in the application, such as log files that it rotates itself, breaks with several processes.
