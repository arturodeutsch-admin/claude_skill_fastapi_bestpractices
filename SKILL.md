---
name: fastapi-route-per-file
description: Build, extend, split and review layered (N-tier) FastAPI backends in which every route has its own file with its Pydantic models, its use case has its own file in logic/, data access goes through stored procedures and services/ holds the adapters to external systems. Use when adding or changing a route or endpoint, creating a FastAPI project, splitting a large routes, logic or models file, migrating an API to Python, defining Pydantic models for a route, adding login, sessions or attempt limits with Redis, choosing optional features such as Rollbar, adding a blank route with new_route.py, or reviewing or auditing the structure, security or architecture of an existing Python API with an HTML report, especially one that uses SQL Server or PostgreSQL.
license: MIT
metadata:
  author: Arturo Deutsch
  version: 1.7.0
---

# FastAPI in layers: one file per route

Author: Arturo Deutsch

A layered (N-tier) API with a data access layer based on stored procedures, for SQL Server or PostgreSQL. The goal is that adding or changing a route never touches another route that is already in production. `architecture.md` explains the strategy to people.

## Layers

| Folder | Layer | Does | Does not |
|---|---|---|---|
| `routes/` | HTTP | URL, access, Pydantic models, documentation | SQL, business rules |
| `logic/` | Application (use cases) | Business rules, order of the steps, meaning of each result | Know about HTTP or FastAPI |
| `database/` | Data access | Connections, stored procedure calls, timeouts | Decide what a result means |
| `services/` | External integrations (adapters) | E-mail, printers, other APIs | Business rules, call the database |
| `core/` | Shared base | Settings, security, errors, Swagger, loader | Import any other layer |

Imports go down only: `routes` → `logic` → `database` and `services` → `core`. The only exception is that `routes` imports `get_database` to inject the connection.

## Rules

1. **One route, one file** in `routes/<area>/`, with its definition and its `Request` and `Response` models.
2. **One use case, one file** in `logic/<area>/`, with the same name as its route.
3. **A new route only adds files**: the route, its logic, its test and its documentation. If it needs an edit in another route, the design is wrong.
4. **Models are not shared between routes**, even when the fields are the same. Repeating five lines costs less than a change that breaks another route.
5. **Routes do not import each other, and neither do use cases.** What several really need goes in `_shared.py` of the area, or in `core/`, `services/` or `database/`.
6. **Routes require a token by default.** A public route says so in its own file and is listed in the test of public routes.
7. **New routes validate with Pydantic.** Existing routes keep their current behaviour until their clients are confirmed.
8. **Never skip a file that fails to load.** The application must not start, and the tests must catch it before deployment.
9. **Use `def`, not `async def`, when the route calls a blocking driver** such as `pyodbc`, `psycopg` or `requests`. In an `async def` route, one slow query stops all the others.
10. **Every new route is documented in Swagger** from its own file: summary, response model, field descriptions and errors. See [references/swagger.md](references/swagger.md).
11. **Sessions and failed logins live in Redis**, shared by all the servers, in every API with a login. Failed logins are counted by user and by address, before checking the password, and never by the 401 code. If Redis fails, the API keeps working and logs an error. See [references/auth.md](references/auth.md).

## Layout

```
main.py                 creates the app and loads each area
new_route.py            creates a blank route
core/                   settings, security, errors, route loader, base models
database/               connections and stored procedure calls
services/               one adapter per external system
logic/<area>/
  _shared.py            optional
  <route_name>.py       one use case
routes/<area>/
  _shared.py            optional
  <route_name>.py       one route
tests/
  test_route_files.py   checks the layers and the public routes
  test_new_route.py     checks new_route.py
  test_swagger.py       checks that every route is documented
  <area>/test_<route_name>.py
```

One folder per area, no deeper. File names use `snake_case`, whatever the URL is: `/Loans/RegisterReturn` lives in `register_return.py`.

## Before starting

Look at the project first and follow what it already has:

- **It has its own wrapper** that adds logs, errors or documentation to every route: keep it, and use the `Route` form in [references/route-files.md](references/route-files.md).
- **It is a new project or uses plain FastAPI:** use the `APIRouter` form and the files in `assets/`.
- **It is not organised this way yet:** do not reorganise it as part of another change. Propose it and wait for approval.

## Tasks

### Create a project

1. Create the structure above. It is not optional.
2. Show the menu in [references/features.md](references/features.md) so that the user chooses the database, SQL Server or PostgreSQL, and the optional features: error tracking, audit log and others. Wait for the answer before installing or writing any of them.
3. Set up the database following [references/databases.md](references/databases.md).
4. Set up Swagger following [references/swagger.md](references/swagger.md), closed by default in production.
5. If the API has a login, add the sessions and the limit of attempts following [references/auth.md](references/auth.md). They are not optional.
6. Copy `assets/new_route.py` next to `main.py`, with its test, and mention it in the README of the project.
7. Add only what was chosen, and record it in `docs/features.md`.

Show the same menu when the user asks to add or remove features. Do not show it when adding a route.

### Add a route

1. Confirm the area, method, URL, stored procedure, parameters, result columns, controlled error codes and who may call it. Ask for what cannot be found; do not guess the columns of a procedure.
2. Create the blank files with `python new_route.py <area> <name> --summary "..."`, following [references/new-route.md](references/new-route.md). Do what it prints as `BY HAND`. If the project does not have the script, create `routes/<area>/<name>.py` and `logic/<area>/<name>.py` from the example in `assets/`, and offer to add it.
3. Write the use case, and the models following [references/pydantic.md](references/pydantic.md).
4. Add its test: valid request, missing or invalid field, no token, empty result, controlled error and database error.
5. Run all the tests. Check with `git diff --stat` that no other route changed.

### Change an existing route

1. Edit only its files. If the change seems to need `_shared.py` or a shared layer, list the routes that would be affected and say so before editing.
2. Keep the URL, field names, types, defaults and response format, unless the request is to change them.
3. If clients would notice the change, create a new route, such as one under `/v2`, and leave the current one working.

### Split an existing project

Follow the steps in [references/route-files.md](references/route-files.md#splitting-an-existing-project). It is only a move: do not fix bugs, change validation or rename fields in the same change. Write down the problems found and report them.

### Add an optional feature

Follow [references/features.md](references/features.md), and read its section in [references/practices.md](references/practices.md) first.

### Add or change a login

Follow [references/auth.md](references/auth.md). If the API is already in use, tell the user first that everyone will have to log in once.

### Run it on a server

With pm2, under its own restricted user without login, never as root. Follow [references/deployment.md](references/deployment.md), and include `ecosystem.config.js` in new projects.

### Audit an existing project

Follow [references/audit.md](references/audit.md): read the project without changing it, and create the HTML report with `scripts/audit.py`. If there is an earlier audit, make the next version and show the progress.

For a quick review without a report, use [references/review.md](references/review.md). In both, report only what the code or a test shows, with file and line.

## Always

- Send values to SQL as parameters, never inside the text of the query.
- Take the identity of the user from the token. Do not trust a user, client or project ID from the body without checking it.
- Keep passwords, tokens and connection strings in the environment, out of the code, logs, examples and default values.
- Give every external call a timeout.
- Test with a simulated database, e-mail service and printer. Do not run procedures on a real database without authorization.
- Do not commit, push, restart services or change production unless asked.

## Avoid

- Running the API, or its pm2, as root or as a person's user.
- Sessions, attempts or any other shared state in the memory of the process.
- A central list that must be edited for each new route.
- A general model with fields for many routes.
- Microservices, queues, caches, an ORM or a repository layer without a measured problem that they solve.
- Automatic retries in operations that write: they can record the same operation twice.
