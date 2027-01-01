# Route files

Contents: [APIRouter form](#apirouter-form) · [Route form](#route-form) · [Shared code](#shared-code) · [Splitting an existing project](#splitting-an-existing-project) · [What this does not protect](#what-this-does-not-protect)

## APIRouter form

For new projects and plain FastAPI. Each route has two files with the same name:

- `routes/<area>/<name>.py` exposes a `router` with exactly one route, and has the models. It only translates between HTTP and the use case.
- `logic/<area>/<name>.py` has the use case. It receives plain values and the database, returns data, and raises the errors of `core/errors.py`. It can be tested without HTTP.

See both in `assets/routes/loans/` and `assets/logic/loans/`.

`main.py` loads each area once and does not change when routes are added:

```python
import routes.loans
from core.docs import docs_urls
from core.errors import add_app_errors
from core.models import add_validation_errors
from core.route_loader import load_area
from core.security import require_user

app = FastAPI(title="Loans API", version="1.0.0", **docs_urls(settings.docs_enabled))
add_app_errors(app)
add_validation_errors(app)
app.include_router(load_area(routes.loans, prefix="/loans", require_user=require_user))
```

`load_area` (in `assets/core/route_loader.py`):

- imports every file of the folder, except those that start with `_`;
- requires a token on every route, except in files with `PUBLIC = True`;
- adds to Swagger the group of the area and the errors 401, 422 and 500;
- fails at startup if a file does not import, has no `router`, has more than one route, or repeats a URL.

`require_user` validates the token and its session and returns the user, or raises 401. It is in `assets/auth/core/security.py`: see [auth.md](auth.md).

## Route form

For projects with their own wrapper, where a central function adds logs, errors and documentation to each route. Each file exposes `route`:

```python
# routes/printing/print_label.py
from core import errors
from core.route import Route
from logic.printing import print_label
from models.printing.print_label import Request

route = Route("print_label", print_label.run, Request, auth=False, on_error=errors.printing, summary="...")
```

In these projects the logic usually receives the model itself. Put it then in `models/<area>/<name>.py`, still one per route, so that `logic/` does not import `routes/`.

The loader passes it to the existing wrapper, here `Endpoints.add`:

```python
# core/route.py
import pkgutil
from collections.abc import Callable
from dataclasses import dataclass
from importlib import import_module
from types import ModuleType
from typing import Any


@dataclass(frozen=True)
class Route:
    name: str
    handler: Callable[..., Any]
    model: type | None = None
    auth: bool = True
    method: str = "POST"
    on_error: Callable[..., Any] | None = None
    summary: str = ""


def load_routes(package: ModuleType, endpoints: Any) -> None:
    seen: dict[str, str] = {}
    for info in pkgutil.iter_modules(package.__path__):
        if info.name.startswith("_"):
            continue
        route = import_module(f"{package.__name__}.{info.name}").route
        if other := seen.get(route.name.lower()):
            raise RuntimeError(f"Route {route.name} is in both {other}.py and {info.name}.py")
        seen[route.name.lower()] = info.name
        endpoints.add(**vars(route))
```

The fields of `Route` must have the same names as the arguments of the wrapper. If the wrapper defaults to public and `Route` to protected, write `auth` explicitly in every route while splitting.

In this form a public route has `auth=False` instead of `PUBLIC = True`. Adapt `assets/tests/test_route_files.py` so that its list of public routes is compared with that value.

## Shared code

Move code to `_shared.py` only when several routes must change together, such as a format that is the same by contract. If two routes only look alike today, repeat the code. The same applies in `logic/`.

`_shared.py` must not contain request models. A change in it affects every route that imports it, so run the tests of the whole area and say in the commit which routes use it.

## Splitting an existing project

1. **Get approval** and work in a new branch.
2. **Save the current state:** the tests pass, and keep a copy of the OpenAPI document (`json.dumps(app.openapi(), sort_keys=True)`).
3. **Make sure tests protect each route** before moving it: URL, method, access, procedure, parameters, timeout and response. Add the missing ones first.
4. **Start with the smallest area**, show the result, and continue once the format is approved.
5. **Move each route:** definition, use case and a model with only its fields. Copy types and defaults exactly: the same field may be a number in one route and text in another.
6. **After each group,** run all the tests and compare the OpenAPI document with the saved one. It must be identical, apart from the order.
7. **Delete the old files** only when nothing imports them.
8. **Add `new_route.py`**, adapted to the form of the routes, so that the next ones start well. See [new-route.md](new-route.md).

A smaller model has one visible effect: fields that the client sends but the route does not use no longer appear in logs that print the model.

## What this does not protect

- All routes share one process. An import error in one file stops the application, which is why the tests must run before each deployment.
- `core/`, `database/`, `services/` and `_shared.py` still affect many routes. Ask for a stricter review of changes there.
- A slow route can use up the capacity of the others. Set timeouts and limits.
