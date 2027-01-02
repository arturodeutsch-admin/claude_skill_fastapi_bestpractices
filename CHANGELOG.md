# Changelog

Changes to the `fastapi-route-per-file` skill. The newest version comes first, and the numbers follow [semantic versioning](https://semver.org/).

**Author:** Arturo Deutsch

## [1.7.0] - 2027-01-02

### Added

- The blocking strategy for failed logins, in `references/auth.md`: what each count stops, and why it does not use the 401 code.
- One count for each address shared by logins and recovery codes, so that changing the user or the device ID does not avoid it.
- `LOGIN_LOCK_MINUTES`, in `.env`: minutes until the failed logins are forgotten, 15 by default.
- An IPv6 client is counted by its /64 network.
- The README lists the features and the rules.
- The review checklist covers one password tried with many users, and many attempts at the same moment.

### Changed

- `_shared.attempt(...)` replaces `check_attempts` and `clear_attempts`. Projects that copied `assets/auth/` must copy `rate_limit.py` and `_shared.py` again and change their login.
- Correct logins and failures of the database no longer count for the address. Its limit goes from 500 to 100, and the time from 10 to 15 minutes.
- All the limits are checked and counted in one step, and a blocked attempt is not counted.

## [1.6.0] - 2027-01-01

### Added

- Audit of existing projects, also those not created with this skill. `scripts/audit.py` reads the facts of the code without running it, and creates an HTML report of the findings.
- Progress between audits: what was fixed, what is new and what was opened again. A finding cannot disappear, and texts that look like a password are refused.
- `new_route.py`, for every project: it asks for the name of a route and creates its blank files and its test. It loads the area and adds the route to the public list when needed.
- Two tests in `test_route_files.py`: no blank route is left, and every area is loaded by `main.py`.
- `references/audit.md` and `references/new-route.md`.

### Changed

- New routes start with `new_route.py` instead of copying the example.
- The installation also copies the `scripts` folder.

## [1.5.0] - 2027-01-01

### Added

- Sessions in Redis, with code and tests: a login in one server is valid in all of them.
- `core/security.py`, with the token and `require_user`. Before, each project had to write it.
- If Redis fails, the API keeps working: tokens are accepted by their signature and expiry, attempts are not limited, and an error is logged. Redis is not asked again for five seconds.
- A wrong Redis password or an invalid `REDIS_URL` stops the start, without showing the password.
- `references/auth.md`, with the setup, several servers and how to apply it to an API already in use.
- `references/deployment.md`: how to run the API with pm2 under a restricted user without login, and how to move one that runs as root.

### Changed

- Sessions and the limit of login attempts are no longer optional: every API with a login has them. They were removed from the menu.
- The review checklist covers sessions in Redis, what happens if it fails, and the user that runs the API.
- The code moved from `assets/optional/rate_limiting/` to `assets/auth/`. `RateLimiter` now receives a `RedisStore`.

### Fixed

- `test_swagger.py` rejected a public login that documents its error 401.

## [1.4.1] - 2026-12-31

### Added

- `architecture.md`, with the same content as `architecture.html`, to read it directly on GitHub.

### Changed

- The README links to the Markdown version and has the address of the repository.

## [1.4.0] - 2026-12-31

### Added

- Swagger as part of the base: `references/swagger.md`, `core/docs.py` and a test that every route is documented.
- The errors of each route appear in Swagger.
- Setting to close Swagger in production.

### Changed

- `architecture.html` is up to date with the databases, Swagger, the optional features and the tests.

### Fixed

- Swagger showed error 422 in a different format from the one the API returns.

## [1.3.0] - 2026-12-31

### Added

- Support for PostgreSQL as well as SQL Server. The menu asks for the database when creating a project.
- Ready `database/client.py` for each one, with connections, timeouts and tests. Before, each project had to write it.
- `references/databases.md`, with the setup and the differences.

### Changed

- The example calls the procedure with neutral names, without `@`.

## [1.2.2] - 2026-12-31

### Added

- MIT License.
- `.gitignore`, so that `.env` files and keys are not committed by mistake.

### Changed

- Generic names in the examples.
- Installation steps from a cloned repository.

## [1.2.1] - 2026-12-31

### Changed

- The whole skill is now in English: README, changelog, example code and its messages.

## [1.2.0] - 2026-12-31

### Added

- Menu of optional features when creating a project, or with `/fastapi-route-per-file features`. The choice is saved in `docs/features.md`. The folder structure and the layers are still required.
- Rate limiting for login and recovery codes, with Redis, code and tests.
- Error tracking with Rollbar, with code and tests. It does not send local variables.
- `TooManyRequests` error (429) with the `Retry-After` header.
- Guide to general limits in Nginx and to DDoS protection before the server.
- This changelog.

### Changed

- `core/errors.py` also handles unexpected errors: it logs them and answers 500 without internal details.
- The review checklist includes rate limits and the maximum request size.

## [1.1.0] - 2026-12-31

### Added

- `logic/` layer, with one file per use case and the same name as its route.
- `architecture.html`, which explains the layered architecture.
- `core/errors.py`, so that `logic/` reports errors without knowing about HTTP.
- `references/practices.md`, with practices for sessions, passwords, several databases, audit log, cache and several languages.
- Rule to use `def` in routes that call blocking drivers.

### Changed

- Routes only handle HTTP. The logic they had moves to `logic/`.
- The rules test also checks that each layer imports only the ones below it.

## [1.0.0] - 2026-12-31

### Added

- First version: one file per route, with its own Pydantic models.
- Automatic loading of routes, with a token required by default and without skipping broken files.
- Guides to create, change and split routes, define models and review a project.
- Example route and test of the rules.
