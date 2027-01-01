# Menu: database and optional features

The user chooses the database and what else the project includes. The structure is not part of the menu.

## Always included, do not ask

Folders and layers, one file per route and per use case, own models, token by default, SQL parameters, timeouts, errors without internal details, Swagger (closed by default in production), `test_route_files.py`, `test_swagger.py` and `new_route.py` with its test.

**If the API has a login**, also the sessions and the limit of attempts in Redis, following [auth.md](auth.md). Do not offer them as an option. Say that they need a Redis, and ask whether there is one that the project can use.

## When to show the menu

- When creating a project.
- When the user asks to add, remove or see the features, for example with `/fastapi-route-per-file features`.

Do not show it when adding or changing a route. If the project has `docs/features.md`, that is the answer: read it instead of asking again. An existing project without that file is not a new project: detect what it already uses.

## How to ask

1. Look at the project and the request first. Do not ask about what the user already decided, and say which features are already present.
2. Ask with `AskUserQuestion`, with the four questions below in one call. The database is one answer (`multiSelect: false`) and is required. The other three use `multiSelect: true`. Leave out the database if the project or the request already says which one. If that tool is not available, write the same options as a numbered list and wait for the answer.
3. Say in each option what it needs, so that the user knows the cost before choosing.
4. Wait for the answer. Do not choose for the user or install anything before it. "None" is a valid answer in the last three. If it comes together with other options, ask which one is right.

| Question | Option | Gives | Needs |
|---|---|---|---|
| Database (required) | SQL Server | Calls stored procedures | The ODBC driver of the system |
| | PostgreSQL | Calls functions that return rows | Nothing else |
| Protection | Password migration | Moves from MD5 to bcrypt or Argon2 at login | Finding every system that reads the passwords |
| | None | | |
| Operation | Error tracking | Sends unexpected errors to Rollbar or Sentry | An account and its token |
| | Audit log | Saves each request, with an ID, in a table | A database for the records |
| | Database health | Answers 503 at once if the database is down | Nothing else |
| | None | | |
| Data | Several databases | One database per client or project | A table with the name of each one |
| | Read cache | Copy of queries that are read a lot | Redis, and a measured problem |
| | Several languages | Messages by code and language | A table or file with the texts |
| | None | | |

Ask a second time only for what the choice leaves open: Rollbar or Sentry, and whether there is a Redis for the read cache. Never ask for a password or token in the chat: the user writes it in `.env`.

## After the answer

1. Show in a few lines what will be created and which packages will be installed.
2. Copy the ready files, or write the feature following [practices.md](practices.md):

| Feature | Files | Package |
|---|---|---|
| SQL Server | `assets/databases/sqlserver/`, see [databases.md](databases.md) | `sqlalchemy`, `pyodbc` |
| PostgreSQL | `assets/databases/postgresql/`, see [databases.md](databases.md) | `sqlalchemy`, `psycopg[binary]` |
| Login, if the API has one | `assets/auth/`, see [auth.md](auth.md) | `redis`, `pyjwt` |
| Error tracking with Rollbar | `assets/optional/rollbar/` | `rollbar` |
| The others | Written for the project | Depends on the case |

   The folders inside `assets/databases/<database>/` and `assets/optional/<feature>/` match those of the project. Do not overwrite existing files.
3. Add only the packages and settings of the chosen features, with their names in `.env.example`.
4. Do not leave code, settings or packages of features that were not chosen.
5. Each feature has its tests. Run all of them.
6. Record the choice in `docs/features.md`: the database, and a table with the feature, yes or no, and the date.

To remove a feature later, first list the files, settings and routes that use it, and wait for approval.
