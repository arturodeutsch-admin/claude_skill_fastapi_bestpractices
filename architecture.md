# Layered FastAPI architecture, one file per route

Strategy of the `fastapi-route-per-file` skill, version 1.7.0. Author: [Arturo Deutsch](https://www.linkedin.com/in/arturo-deutsch/). MIT License.

**The strategy is a layered (N-tier) API with a data access layer based on stored procedures, for SQL Server or PostgreSQL.** It is a practical, REST-style FastAPI project: `logic/` is the application or use-case layer, and `services/` is the integration layer, with one adapter for each external system.

On top of the layers, there is one rule about files: each route has its own. A developer can add or change a route without opening the ones already in production.

## The layers

```text
          Client: mobile app, web page, another system
                              |
                              |  HTTP
                              v
 +---------------------------------------------------------+
 | routes/    HTTP layer                                   |
 | URL, access, Pydantic models and documentation          |
 +---------------------------------------------------------+
                              |
                              |  plain values
                              v
 +---------------------------------------------------------+
 | logic/     Application layer                            |
 | Use cases: business rules, order of the steps,          |
 | meaning of each result                                  |
 +---------------------------------------------------------+
               |                             |
               v                             v
 +---------------------------+ +---------------------------+
 | database/                 | | services/                 |
 | Data access layer         | | Integration layer         |
 | Connections, stored       | | One adapter per           |
 | procedure calls, timeouts | | external system           |
 +---------------------------+ +---------------------------+
               |                             |
               v                             v
    SQL Server or PostgreSQL     E-mail, printers, other APIs
```

Calls go down, and each layer only knows the ones below it. All of them can use `core/`, which holds settings, security, errors, Swagger and the route loader.

| Folder | Question it answers | Must not contain |
|---|---|---|
| `routes/` | What does the client send and receive, and who may call? | SQL or business rules |
| `logic/` | What has to happen, and in what order? | FastAPI, URLs or HTTP codes |
| `database/` | How is a procedure called? | Decisions about what a result means |
| `services/` | How do we talk to that external system? | Business rules or database calls |
| `core/` | What does the whole project share? | Imports from the other layers |

### Why `logic/` and `services/` are separate

In many projects, “services” means business logic. Here it does not. `logic/` decides that a report must be sent, to whom and when. `services/` only knows how to deliver an e-mail through the current provider. If the provider changes, one adapter changes and no business rule is touched.

### Why it is “pragmatic”

- **The stored procedures are part of the design.** They already hold much of the data logic and other systems use them, so the API calls them instead of copying them into an ORM.
- **There is no repository layer.** The procedure already separates the API from the tables. Another layer would only repeat its name.
- **`logic/` uses `database/` directly.** A strict Clean or Hexagonal architecture would put an interface between them. Here, passing the connection as a parameter is enough to replace it in tests.
- **It is REST-style, not pure REST.** It uses JSON, HTTP codes and clear URLs, but many operations are actions, such as “register a loan”.

## One file per route

```text
main.py                           creates the app and loads each area
new_route.py                      creates a blank route
core/                             settings, security, errors, Swagger, loader
database/client.py                SQL Server or PostgreSQL
services/                         one adapter per external system
logic/loans/register_loan.py      the use case
routes/loans/register_loan.py     URL, access, Request and Response
tests/loans/test_register_loan.py
tests/test_route_files.py         checks the layers
tests/test_swagger.py             checks the documentation
docs/features.md                  database and features chosen
```

The three `register_loan` files share a name, so everything about a route is easy to find. Four decisions keep routes independent:

- **Models are not shared.** A model used by twenty routes means that one change can break twenty routes. Repeating a few fields is cheaper.
- **Routes load automatically.** There is no central list to edit, which also avoids Git conflicts.
- **Routes and use cases do not import each other.** What an area really shares is in its `_shared.py`.
- **A broken file stops the start.** If the loader skipped it, the API would look healthy with a route missing.

## A request, step by step

A handheld records a loan with `POST /loans/register`:

1. **`core/`** validates the token and gets the user.
2. **`routes/`** validates the data with Pydantic. If the project is missing, it answers 422 and nothing else runs.
3. **`logic/`** checks that the user has access to that project, then asks for the procedure to be run.
4. **`database/`** sends the values as parameters, applies the timeout and returns the rows.
5. **`logic/`** interprets the rows: recorded, or rejected because the item is already on loan.
6. **`routes/`** returns the `Response` model. If there was an error, `core/` turns it into its HTTP code.

### The route: only HTTP

```python
class Request(StrictRequest):
    project_id: int = Field(gt=0, description="Project", examples=[1])
    operation: Literal["loan", "return"] = Field(description="Loan or return")
    rfids: list[Epc] = Field(min_length=1, max_length=5000, description="RFID codes")


@router.post(
    "/register",
    response_model=Response,
    summary="Records a loan or a return",
    responses=error_responses(403, 409, 503),
)
def register_loan(body: Request, user: ..., db: ...) -> dict:
    return use_case.register_loan(
        db, user_id=user.id, allowed_projects=user.project_ids, **body.model_dump()
    )
```

### The use case: only the business

```python
def register_loan(db, *, user_id, allowed_projects, project_id, operation, rfids) -> dict:
    if project_id not in allowed_projects:
        raise NotAllowed("You do not have access to this project")
    rows = db.call("loans.register_loan", {...}, timeout=30)
    if not rows:
        raise ServiceUnavailable("The database did not return a result")
    if rows[0]["code"] < 0:
        raise Conflict(rows[0]["message"])
    return {"code": rows[0]["code"], "message": rows[0]["message"]}
```

The use case does not know about HTTP, so it can be tested without a server, and a scheduled task could also use it. These are shortened versions; the complete files are in `assets/`.

## SQL Server or PostgreSQL

The skill has a client for each one, with the same `db.call(...)`. Routes and use cases are written the same way, and only `database/client.py` is different.

|  | SQL Server | PostgreSQL |
|---|---|---|
| What is called | A stored procedure | A function that returns rows |
| Transaction | The procedure controls it | Each call is one transaction |
| Driver | `pyodbc` and the ODBC driver of the system | `psycopg` |

## Errors

`logic/` says what happened, and `core/errors.py` decides the code:

| Situation | Raised by | HTTP code |
|---|---|---|
| Missing or invalid token | `core/` | 401 |
| No access to that project | `logic/` | 403 |
| The item does not exist | `logic/` | 404 |
| The procedure rejected the operation | `logic/` | 409 |
| Invalid field | Pydantic, in `routes/` | 422 |
| Too many attempts | `services/` | 429 |
| Database or service unavailable | `database/`, `services/` or `logic/` | 503 |
| Anything unexpected | Any layer | 500 |

Messages never include table names, SQL text or answers from other systems. The detail goes to the log.

## Login and sessions

In every API with a login, **sessions and failed logins are kept in Redis**, shared by all the servers. A user can log in to one server and the load balancer can send the next request to another.

| | With Redis | If Redis fails |
|---|---|---|
| Token | Signature, expiry and session | Signature and expiry |
| Login attempts | Limited by user and by address | Not limited |
| Logout | Closes the session in all the servers | Answers 503 |

Failed logins have three counts in 15 minutes, which `LOGIN_LOCK_MINUTES` can change: 10 for a user in an address, 50 for a user in any address, and 100 for an address with any user. The last one stops a single password tried with many users. Each attempt is counted **before checking the password**, so that many at once do not pass, and given back if the login is correct or the database fails. An expired token is not a failed login, so the 401 code is never counted.

**A Redis failure does not stop the API**, but it lowers the protection, so the error in the log needs an alert. Users who log in during the failure must do it again when Redis is back. The details are in [references/auth.md](references/auth.md).

## Swagger

**Every new route is documented from its own file**, so the documentation changes together with the code. FastAPI creates the page in `/docs`.

- **What it shows:** a summary, every field with its description and limits, the answer, and the errors that the route can give.
- **Trying a route:** the **Authorize** button accepts the token of the login. It runs the real operation.
- **In production it is closed by default**, because it would show every route to anyone. Closing it does not replace the token.

## New and existing routes

|  | New routes | Existing routes |
|---|---|---|
| Validation | Strict, with Pydantic | As before, until clients are confirmed |
| HTTP codes | The real one | As before, even if errors use 200 |
| Response | Declared model | Same fields and format |
| Swagger | Complete, checked by a test | Improved without changing the answer |
| To change them | In their own files | A new version, such as `/v2` |

## How the rules are kept

- **The test `test_route_files.py`** reads the imports. It fails if a layer uses one above it, if `logic/` imports FastAPI, or if two routes depend on each other.
- **The test `test_swagger.py`** fails if a route has no summary, response model or field descriptions.
- **The script `new_route.py`** creates each new route with the same form, and a test fails until it is finished.
- **The audit** reviews a project, also one created without this skill, and shows the progress in an HTML page.
- **The list of public routes** is in `test_route_files.py`. Opening a route to the public is a visible decision in the review.
- **The loader** requires a token by default, and refuses broken files and repeated URLs.

These checks only protect production if they run before every deployment, ideally on each pull request.

## What is required and what is optional

**The structure is required**: folders, layers, one file per route, token by default, Swagger and the tests that check them. An API with a login also needs its sessions in Redis. A database must be chosen, SQL Server or PostgreSQL.

**The rest is chosen from a menu.** When a project is created, the skill asks for the database, SQL Server or PostgreSQL, and which features to include. It adds only those and records the choice in `docs/features.md`. The menu can be opened again with `/fastapi-route-per-file features`.

| Feature | What it does | Needs |
|---|---|---|
| Password migration | Moves from MD5 to bcrypt or Argon2 | Finding every system that reads them |
| Error tracking | Sends unexpected errors to Rollbar or Sentry | An account |
| Audit log | Saves each request, with an ID | A database for the records |
| Database health | Answers 503 at once if the database is down | Nothing else |
| Several databases | One database per client or project | A table with their names |
| Read cache | Copy of queries that are read a lot | Redis |
| Several languages | Messages by code and language | A table or file with the texts |

Both databases, the login and Rollbar come with code and tests. The others are written for each project.

### Three levels of protection

- **DDoS: before the server.** A service such as Cloudflare or the hosting provider. The API cannot stop this traffic, because it has already arrived.
- **General limits: in the proxy.** Requests per address, maximum size and timeouts, for example in Nginx.
- **Login and recovery codes: in the API.** Attempts by user and by address, counted in Redis so that all the processes share them.

## How each feature should be built

These practices come from reviewing working FastAPI projects. The details are in `references/practices.md`.

| Need | Practice | Layer |
|---|---|---|
| Stop password guessing | Limits by user and address, called before checking the password | `logic/`, `services/` |
| Log out or close a session | Active sessions in Redis, checked in one place | `core/`, `services/` |
| Leave MD5 behind | Change each password to bcrypt or Argon2 at login, after finding every system that reads it | `logic/` |
| One database per client | Name taken from the main database, access checked, connections reused | `database/` |
| Procedures that print messages | Advance to the first result with columns | `database/` |
| Follow a request | ID in every log line and in a response header | `core/` |
| Audit without delaying the client | Limited queue and a separate task that writes the records | `core/`, `database/` |
| Know about errors | Rollbar or Sentry through an adapter that never stops the API | `services/` |
| Do not wait for a database that is down | Periodic check and an immediate 503 | `database/` |
| Lists read very often | Copy in Redis that is not replaced by an empty result | `services/` |
| Several languages | Message codes, with the texts in a table | `logic/` |
| Slow queries | `def` routes with blocking drivers, so one does not stop the rest | `routes/` |

## How it runs

**With pm2, under its own user without login, never as root.** If the API or a package has a flaw, the attacker gets only what that user can do.

| | The restricted user |
|---|---|
| Code | Can read it, not change it |
| Settings (`.env`) | Can read only its own |
| Logs and reports | Can write in their folders |
| `sudo`, `docker`, SSH | No access |

pm2 also runs as that user, and starts with the server. The steps are in [references/deployment.md](references/deployment.md).

## What it costs

- **More files and some repeated code.** It is the price of independent routes.
- **Shared layers still carry risk.** A change in `core/`, `database/` or `services/` can affect every route and needs a stricter review.
- **All the routes run in one process.** The files are separate, but a serious failure or an overload still affects them all.
- **It depends on the chosen database.** Much of the logic is in its procedures. Moving from SQL Server to PostgreSQL means rewriting them, even though the routes stay the same.

For an API with three or four simple routes, this is more structure than needed. It pays off when there are many routes, several developers, or clients that cannot be updated at the same time as the API.

## Add a route

1. Confirm the procedure, its parameters, columns and error codes, and who may call it.
2. Run `python new_route.py`. It asks for the name and creates the blank files.
3. Write the models, field descriptions and errors in `routes/<area>/`, and the use case in `logic/<area>/`.
4. Test a valid request, an invalid one, one without a token, an empty result, a controlled error and a database error.
5. Run all the tests, look at the route in Swagger, and check that no other route changed.
