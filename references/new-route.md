# new_route.py: add a blank route

Author: Arturo Deutsch

`new_route.py` is part of every project, next to `main.py`. People and Claude use it to start a route, so that all of them have the same form and no step is forgotten.

```bash
python new_route.py
```

It asks for the area, the name, the method, the URL, what the route does and whether it is public. To answer everything at once, as Claude does:

```bash
python new_route.py loans register_return --summary "Records a return of items"
```

Options: `--method GET`, `--url returns` (after the prefix of the area, without the first `/`, which Git Bash on Windows would change) and `--public`.

| It creates | It changes, only when needed |
|---|---|
| `routes/<area>/<name>.py` | `main.py`, if the area is new |
| `logic/<area>/<name>.py` | `PUBLIC_ROUTES` in `tests/test_route_files.py`, if it is public |
| `tests/<area>/test_<name>.py` | |

- **It does not overwrite files**, and refuses names or URLs that are not valid or already exist in the area.
- **If something fails, the project stays as it was.**
- **If it does not understand `main.py` or the list of public routes**, it creates the route and prints what to change, in lines that start with `BY HAND`. Do it before continuing.

## A blank route does not reach production

The new route needs a token, appears in Swagger and has one test. Its use case only raises `NotImplementedError`, so **`test_no_blank_routes_are_left` fails until it is written**. This is on purpose: run the tests before each deployment.

To finish it:

1. Write the fields of `Request` and `Response`, following [pydantic.md](pydantic.md).
2. Write the use case in `logic/`.
3. Add the errors that the route can return to `error_responses`, following [swagger.md](swagger.md).
4. Write the tests listed at the end of its test file.
5. Run all the tests.

To cancel it, delete its files and, if they were changed, its lines in `main.py` and `PUBLIC_ROUTES`.

## In an existing project

Copy `assets/new_route.py` and `assets/tests/test_new_route.py` once the project has the folders of this skill. If its routes have another form, such as `Route`, or other names for the database and the token, **change the functions `route_file`, `logic_file` and `test_file` to copy the form of its current routes**. Then create a route in a copy of the project, run the tests and delete the copy.
