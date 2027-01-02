# fastapi-route-per-file

Claude Code skill to create, extend, split and audit FastAPI APIs with **one file per route**. The architecture is layered (N-tier): `routes/` handles HTTP and defines the Pydantic models, `logic/` holds the use cases, `database/` calls the stored procedures of SQL Server or PostgreSQL and `services/` connects to external systems. This way, adding or changing a route does not touch the ones already in production.

**The full strategy is explained in [architecture.md](architecture.md)**, which can be read here on GitHub. The same content is in [architecture.html](architecture.html), to open in a browser after downloading it.

**Author:** [Arturo Deutsch](https://www.linkedin.com/in/arturo-deutsch/) · **Version:** 1.7.0 · **License:** [MIT](LICENSE) · [Changelog](CHANGELOG.md)

## Installation

For all your projects:

```bash
git clone https://github.com/arturodeutsch-admin/claude_skill_fastapi_bestpractices.git fastapi-route-per-file
cd fastapi-route-per-file
mkdir -p ~/.claude/skills/fastapi-route-per-file
cp -r SKILL.md references assets scripts ~/.claude/skills/fastapi-route-per-file/
```

For a single project, use `.claude/skills/fastapi-route-per-file` inside its folder.

Then open a new Claude Code session.

## Usage

Claude uses it when the task matches, or you can call it with `/fastapi-route-per-file`. Examples:

- "Add a route in loans that calls procedure X"
- "Split the printing routes into one file per route"
- "Audit this project and create the HTML report"
- "Audit it again and show the progress"

## Add a route

Every project includes `new_route.py`. It asks for the name of the route, creates its blank files and its test, and changes `main.py` only if the area is new:

```bash
python new_route.py
```

A test fails until the route is finished, so a blank route does not reach production. See [references/new-route.md](references/new-route.md).

## Audit an existing project

The skill also works with projects that were not created with it, and does not change them. Claude reviews the code and creates an HTML page with each finding, its risk, its evidence and how to fix it. The next audits show the progress. See [references/audit.md](references/audit.md).

## Database

It works with **SQL Server** (stored procedures) and **PostgreSQL** (functions that return rows). Each one has a ready client, with the same `db.call(...)`, so the routes and the use cases are written the same way.

## Swagger

Every new route is documented in Swagger from its own file: summary, fields, answer and errors. A test checks it. The page is closed by default in production.

## Login and sessions

In every API with a login, sessions and failed logins are kept in **Redis** and shared by all the servers: a user can log in to one and be served by another. If Redis fails, the API keeps working with the signature of the token, and logs an error. The code and its tests are included. See [references/auth.md](references/auth.md).

## Running it

The API runs with pm2 under its own restricted user without login, never as root, so a flaw in the API does not give control of the server. The steps, permissions and `ecosystem.config.js` are in [references/deployment.md](references/deployment.md).

## Optional features

The folder structure and the layers are required, and a database must be chosen. The rest is optional: when creating a project, Claude shows a menu and adds only what is selected. To see it again, type `/fastapi-route-per-file features`.

| Group | Options |
|---|---|
| Protection | Password migration |
| Operation | Error tracking (Rollbar or Sentry), audit log, database health |
| Data | Several databases, read cache, several languages |

Rollbar includes code and tests. The others are written for each project. The choice is saved in `docs/features.md`.

After 10 failed logins a user is blocked in that address, and after 100 the address is blocked for every user, which stops one password being tried with many users. The limit of login attempts does not protect against DDoS attacks: those are stopped before the server, with a service such as Cloudflare or the hosting provider.

## Contents

| File | Purpose |
|---|---|
| `architecture.md` | Explanation of the architecture for people |
| `architecture.html` | The same explanation as a web page |
| `CHANGELOG.md` | Changes in each version |
| `LICENSE` | MIT License |
| `SKILL.md` | Main rules and steps |
| `references/route-files.md` | File format, automatic loading and how to split an existing project |
| `references/pydantic.md` | Models, validation and compatibility with current clients |
| `references/databases.md` | SQL Server and PostgreSQL: setup and differences |
| `references/swagger.md` | Documentation of the API |
| `references/auth.md` | Login, sessions and attempts in Redis, with several servers |
| `references/deployment.md` | Running it with pm2 and a restricted user |
| `references/features.md` | Menu of the database and the optional features |
| `references/practices.md` | General limits, passwords, several databases, audit log, cache and messages in several languages |
| `references/new-route.md` | How `new_route.py` works |
| `references/audit.md` | Audit of an existing project, with its HTML report |
| `references/review.md` | Checklist of the audit |
| `scripts/audit.py` | Reads the facts of a project and creates the report |
| `assets/new_route.py` | Creates a blank route. It is copied to each project |
| `assets/databases/` | Database client and its tests, for SQL Server and PostgreSQL |
| `assets/auth/` | Token, sessions, limit of attempts and their tests |
| `assets/optional/` | Code of the optional features |
| `assets/` | Starting code: route loader, base models, errors, Swagger, example route and use case, and the tests of the layers and the documentation |

The example route uses `core/security.py` (`User`, `require_user`), which is in `assets/auth/`.

## License

[MIT](LICENSE). Free to use, copy, change and share, also in commercial projects, as long as the copyright notice is kept. It is provided without warranty.
