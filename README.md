# fastapi-route-per-file

## About the author

I'm [Arturo Deutsch](https://www.linkedin.com/in/arturo-deutsch/), a Chief Technology Officer with more than 20 years of experience in software, cloud and IoT. I have led technology for international companies in RFID, GPS fleet tracking and cloud consulting, with teams and clients in the United States, Chile and Colombia. I also founded a GPS tracking company, and I mentor technology startups.

My work covers SaaS platforms, AWS architecture, connected hardware and the modernization of older systems. I created this skill to share a practice I value in that work: adding or changing one part of an API without putting at risk what already runs in production.

## About the skill

Claude Code skill to create, extend, split and audit FastAPI APIs with **one file per route**. The architecture is layered (N-tier): `routes/` handles HTTP and defines the Pydantic models, `logic/` holds the use cases, `database/` calls the stored procedures of SQL Server or PostgreSQL and `services/` connects to external systems. This way, adding or changing a route does not touch the ones already in production.

**The full strategy is explained in [architecture.md](architecture.md)**, which can be read here on GitHub. The same content is in [architecture.html](architecture.html), to open in a browser after downloading it.

**Author:** [Arturo Deutsch](https://www.linkedin.com/in/arturo-deutsch/) · **Version:** 1.7.0 · **License:** [MIT](LICENSE) · [Changelog](CHANGELOG.md)

## Features

Included in every project:

| Feature | What it does | Details |
|---|---|---|
| One file per route | Each route has its own file, models, use case and test, so a change does not touch the others | [route-files.md](references/route-files.md) |
| New routes | `new_route.py` asks for the name and creates the blank files | [new-route.md](references/new-route.md) |
| Database | SQL Server (stored procedures) or PostgreSQL (functions that return rows), with the same `db.call(...)` | [databases.md](references/databases.md) |
| Validation | Strict Pydantic models for new routes. Existing routes keep their behaviour | [pydantic.md](references/pydantic.md) |
| Swagger | Each route is documented from its own file. Closed by default in production | [swagger.md](references/swagger.md) |
| Errors | The right HTTP code for each case, without showing internal details to the client | [architecture.md](architecture.md#errors) |
| Tests of the structure | They fail if a layer imports the wrong one, a route is public without being listed, or its documentation is missing | [architecture.md](architecture.md#how-the-rules-are-kept) |
| Running it | pm2 under a restricted user without login, never as root | [deployment.md](references/deployment.md) |

Included in every API with a login, and needs **Redis**:

| Feature | What it does |
|---|---|
| Shared sessions | A user can log in to one server and be served by another. Logout closes the session in all of them |
| Blocking of failed logins | In 15 minutes, blocks a user in an address after 10 failures, a user in any address after 50, and an address with any user after 100 |
| Works if Redis fails | Tokens are accepted by their signature and expiry, and an error is logged. Meanwhile, attempts are not limited |

The time of the block is set with `LOGIN_LOCK_MINUTES`. See [auth.md](references/auth.md).

For projects that already exist:

| Feature | What it does | Details |
|---|---|---|
| Audit | Reviews the code without changing it and creates an HTML report with each finding, its risk, its evidence and how to fix it. The next audits show the progress | [audit.md](references/audit.md) |
| Split | Moves large files to one file per route, without changing the answers | [route-files.md](references/route-files.md) |

The features that you can choose are in [Optional features](#optional-features).

## Rules

Claude follows these rules when it creates, changes or audits a project:

1. **One route, one file**, with its definition and its `Request` and `Response` models.
2. **One use case, one file**, with the same name as its route.
3. **A new route only adds files.** If it needs a change in another route, the design is wrong.
4. **Models are not shared between routes**, even when the fields are the same.
5. **Routes do not import each other, and neither do use cases.** What several need goes in a shared file.
6. **Routes require a token by default.** A public route says so in its own file and is listed in a test.
7. **New routes validate with Pydantic.** Existing ones do not change until their clients are confirmed.
8. **A file that fails to load is never skipped.** The application does not start.
9. **`def`, not `async def`, when the route calls a blocking driver.** Otherwise one slow query stops all the others.
10. **Every new route is documented in Swagger** from its own file.
11. **Sessions and failed logins live in Redis**, shared by all the servers.

The layers import only downwards: `routes` → `logic` → `database` and `services` → `core`. The full text of the rules is in [SKILL.md](SKILL.md), and the reasons are in [architecture.md](architecture.md).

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

## Optional features

The folder structure and the layers are required, and a database must be chosen. The rest is optional: when creating a project, Claude shows a menu and adds only what is selected. To see it again, type `/fastapi-route-per-file features`.

| Group | Options |
|---|---|
| Protection | Password migration |
| Operation | Error tracking (Rollbar or Sentry), audit log, database health |
| Data | Several databases, read cache, several languages |

Rollbar includes code and tests. The others are written for each project. The choice is saved in `docs/features.md`.

The limit of login attempts does not protect against DDoS attacks: those are stopped before the server, with a service such as Cloudflare or the hosting provider.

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
