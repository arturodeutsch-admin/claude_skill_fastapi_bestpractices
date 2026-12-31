# fastapi-route-per-file

Claude Code skill to create, extend, split and review FastAPI APIs with **one file per route**. The architecture is layered (N-tier): `routes/` handles HTTP and defines the Pydantic models, `logic/` holds the use cases, `database/` calls the stored procedures of SQL Server or PostgreSQL and `services/` connects to external systems. This way, adding or changing a route does not touch the ones already in production.

**The full strategy is explained in [architecture.md](architecture.md)**, which can be read here on GitHub. The same content is in [architecture.html](architecture.html), to open in a browser after downloading it.

**Author:** [Arturo Deutsch](https://www.linkedin.com/in/arturo-deutsch/) · **Version:** 1.4.1 · **License:** [MIT](LICENSE) · [Changelog](CHANGELOG.md)

## Installation

For all your projects:

```bash
git clone https://github.com/arturodeutsch-admin/claude_skill_fastapi_bestpractices.git fastapi-route-per-file
cd fastapi-route-per-file
mkdir -p ~/.claude/skills/fastapi-route-per-file
cp -r SKILL.md references assets ~/.claude/skills/fastapi-route-per-file/
```

For a single project, use `.claude/skills/fastapi-route-per-file` inside its folder.

Then open a new Claude Code session.

## Usage

Claude uses it when the task matches, or you can call it with `/fastapi-route-per-file`. Examples:

- "Add a route in loans that calls procedure X"
- "Split the printing routes into one file per route"
- "Review the structure and security of this API"

## Database

It works with **SQL Server** (stored procedures) and **PostgreSQL** (functions that return rows). Each one has a ready client, with the same `db.call(...)`, so the routes and the use cases are written the same way.

## Swagger

Every new route is documented in Swagger from its own file: summary, fields, answer and errors. A test checks it. The page is closed by default in production.

## Optional features

The folder structure and the layers are required, and a database must be chosen. The rest is optional: when creating a project, Claude shows a menu and adds only what is selected. To see it again, type `/fastapi-route-per-file features`.

| Group | Options |
|---|---|
| Protection | Rate limiting, sessions with logout, password migration |
| Operation | Error tracking (Rollbar or Sentry), audit log, database health |
| Data | Several databases, read cache, several languages |

Rate limiting and Rollbar include code and tests. The others are written for each project. The choice is saved in `docs/features.md`.

Rate limiting does not protect against DDoS attacks: those are stopped before the server, with a service such as Cloudflare or the hosting provider.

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
| `references/features.md` | Menu of the database and the optional features |
| `references/practices.md` | Rate limits, sessions, passwords, several databases, audit log, cache and messages in several languages |
| `references/review.md` | Checklist to review a project |
| `assets/databases/` | Database client and its tests, for SQL Server and PostgreSQL |
| `assets/optional/` | Code of the optional features |
| `assets/` | Starting code: route loader, base models, errors, Swagger, example route and use case, and the tests of the layers and the documentation |

The code in `assets/` expects the project to have `core/security.py` (`User`, `require_user`).

## License

[MIT](LICENSE). Free to use, copy, change and share, also in commercial projects, as long as the copyright notice is kept. It is provided without warranty.
