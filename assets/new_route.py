"""Creates a blank route, with its use case and its test, and changes what the project needs to load it.

    python new_route.py                 asks for each value
    python new_route.py loans register_return --summary "Records a return of items"

It does not overwrite anything, and if something fails it leaves the project as it was. Adjust the templates below if
the project writes its routes in another way.
"""

import argparse
import ast
import builtins
import json
import keyword
import re
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
WITH_BODY = {"POST", "PUT", "PATCH"}
# Names that the route file already uses
TAKEN = {"body", "db", "router", "user", "use_case", "get_database", "require_user", "error_responses"}


class Problem(Exception):
    """Something the user has to correct. Nothing was changed."""


# --- templates


def route_file(area: str, name: str, method: str, url: str, full_url: str, summary: str, public: bool) -> str:
    body = method in WITH_BODY
    imports = ["from core.docs import error_responses"]
    if body:
        imports.append("from core.models import StrictRequest")
    if not public:
        imports.append("from core.security import User, require_user")
    imports += ["from database.client import Database, get_database", f"from logic.{area} import {name} as use_case"]
    request = '''class Request(StrictRequest):
    """What the client sends. One line for each field, with its limits and description:

    project_id: int = Field(gt=0, description="Project", examples=[1])
    """


'''
    arguments = ["    body: Request,"] if body else []
    if not public:
        arguments.append("    user: Annotated[User, Depends(require_user)],")
    arguments.append("    db: Annotated[Database, Depends(get_database)],")
    values = ["db"] + ([] if public else ["user_id=user.id"]) + (["**body.model_dump()"] if body else [])
    return f'''"""{method} {full_url}"""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

{chr(10).join(imports)}

{"PUBLIC = True  # it does not need a token" + chr(10) if public else ""}router = APIRouter()


{request if body else ""}class Response(BaseModel):
    message: str


@router.{method.lower()}(
    {json.dumps(url)},
    response_model=Response,
    summary={json.dumps(summary, ensure_ascii=False)},
    responses=error_responses(503),
)
def {name}(
{chr(10).join(arguments)}
) -> dict:
    return use_case.{name}({", ".join(values)})
'''


def logic_file(name: str, summary: str, public: bool) -> str:
    return f'''"""Use case: {summary}"""

from database.client import Database


def {name}(db: Database{"" if public else ", *, user_id: int"}) -> dict:
    # 1. Check what this user may do. 2. Call the procedure with db.call. 3. Turn its rows into the answer.
    raise NotImplementedError("Blank route: write the use case")
'''


def test_file(name: str, method: str, full_url: str, public: bool) -> str:
    send = f'client.request("{method}", {json.dumps(full_url)}{", json={}" if method in WITH_BODY else ""})'
    check = (
        f"def test_does_not_need_a_token():\n    assert {send}.status_code != 401"
        if public
        else f"def test_needs_a_token():\n    assert {send}.status_code == 401"
    )
    return f'''"""{method} {full_url}"""

from fastapi.testclient import TestClient

from main import app

client = TestClient(app, raise_server_exceptions=False)


{check}


# Pending: valid request, missing or invalid field, empty result, controlled error and database error
'''


# --- checks


def snake_case(text: str) -> str:
    """RegisterReturn, register-return and "Register return" are register_return."""
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", text.strip())
    return re.sub(r"[\s\-_]+", "_", text).lower()


def checked_name(text: str) -> str:
    name = snake_case(text)
    if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
        raise Problem(f"{text!r} is not valid. Use letters without accents, numbers and _, starting with a letter")
    if keyword.iskeyword(name) or hasattr(builtins, name) or name in TAKEN:
        raise Problem(f"{name!r} already has a meaning in Python or in the route file. Use another name")
    return name


def checked_method(text: str) -> str:
    if text.upper() not in METHODS:
        raise Problem(f"The method must be one of {', '.join(METHODS)}")
    return text.upper()


def checked_url(text: str) -> str:
    url = "/" + text.strip().strip("/")
    if not re.fullmatch(r"/[A-Za-z0-9_\-./{}]+", url):
        raise Problem("The URL may only have letters, numbers and - _ . / { }")
    return url


def checked_summary(text: str) -> str:
    summary = " ".join(text.split())
    if len(summary.split()) < 2 or '"""' in summary or "\\" in summary:
        raise Problem("Write what the route does, in a few words")
    return summary.rstrip('"')


def read_python(file: Path) -> tuple[str, ast.Module]:
    source = file.read_text(encoding="utf-8")
    return source, ast.parse(source)


def loaded_areas(tree: ast.Module) -> dict[str, tuple[ast.stmt, str]]:
    """Areas that main.py loads, each with its line and its prefix: load_area(routes.loans, prefix="/loans", ...)."""
    found = {}
    for statement in tree.body:
        for node in ast.walk(statement):
            if not (isinstance(node, ast.Call) and getattr(node.func, "id", "") == "load_area" and node.args):
                continue
            package = node.args[0]
            prefix = next((k.value for k in node.keywords if k.arg == "prefix"), None)
            if isinstance(package, ast.Attribute) and isinstance(prefix, ast.Constant):
                found[package.attr] = (statement, prefix.value)
    return found


def check_url_is_free(root: Path, area: str, method: str, url: str) -> None:
    for file in (root / "routes" / area).glob("*.py"):
        for node in ast.walk(read_python(file)[1]):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.args):
                continue
            first = node.args[0]
            if node.func.attr.upper() == method and isinstance(first, ast.Constant):
                if str(first.value).lower() == url.lower():
                    raise Problem(f"{method} {url} already exists in routes/{area}/{file.name}")


# --- changes in existing files


def with_area(source: str, area: str) -> str | None:
    """main.py with the new area loaded, or None if it is written in a way that this script does not know."""
    tree = ast.parse(source)
    lines = source.splitlines()
    own = [node for node in tree.body if isinstance(node, ast.Import) and node.names[0].name.startswith("routes.")]
    loads = [statement for statement, _ in loaded_areas(tree).values()]
    imported = [node for node in tree.body if isinstance(node, ast.ImportFrom)]
    names = {alias.asname or alias.name for node in imported for alias in node.names}
    has_app = any(isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "app" for n in tree.body)
    if not {"load_area", "require_user"} <= names or not has_app or (loads and not own):
        return None
    last = max((node.end_lineno for node in loads), default=len(lines))
    lines.insert(last, f'app.include_router(load_area(routes.{area}, prefix="/{area}", require_user=require_user))')
    new_import = f"import routes.{area}"
    after = [node.end_lineno for node in own if node.names[0].name < f"routes.{area}"]
    if after:
        lines.insert(max(after), new_import)
    elif own:
        lines.insert(own[0].lineno - 1, new_import)
    else:
        imports = [node for node in tree.body if isinstance(node, ast.Import | ast.ImportFrom)]
        lines.insert(max(node.end_lineno for node in imports), new_import)
    return "\n".join(lines) + "\n"


def with_public(source: str, route: str) -> str | None:
    """test_route_files.py with the route in PUBLIC_ROUTES, or None if the list has comments or another form."""
    for node in ast.parse(source).body:
        if not isinstance(node, ast.Assign | ast.AnnAssign) or node.value is None:
            continue
        target = node.target if isinstance(node, ast.AnnAssign) else node.targets[0]
        if getattr(target, "id", "") != "PUBLIC_ROUTES":
            continue
        text = ast.get_source_segment(source, node.value)
        if "#" in text or not (text == "set()" or isinstance(node.value, ast.Set)):
            return None
        routes = {route} | (set() if text == "set()" else ast.literal_eval(node.value))
        lines = source.splitlines()
        start, end = node.value.lineno - 1, node.value.end_lineno
        before, rest = lines[start][: node.value.col_offset], lines[end - 1][node.value.end_col_offset :]
        items = [f"    {json.dumps(item)}," for item in sorted(routes)]
        lines[start:end] = [before + "{", *items, "}" + rest]
        return "\n".join(lines) + "\n"
    return None


# --- creation


def create(root: Path, area: str, name: str, method: str, url: str, summary: str, public: bool) -> list[str]:
    """Create the files and return what was done. All is checked and prepared before writing."""
    main, rules = root / "main.py", root / "tests" / "test_route_files.py"
    for needed in (main, rules, root / "routes", root / "logic"):
        if not needed.exists():
            raise Problem(f"{needed.relative_to(root)} does not exist. Keep this script in the folder of main.py")
    main_source, tree = read_python(main)
    areas = loaded_areas(tree)
    full_url = (areas[area][1] if area in areas else f"/{area}") + url
    check_url_is_free(root, area, method, url)

    test = root / "tests" / area / f"test_{name}.py"
    if any(file != test for file in (root / "tests").rglob(test.name)):
        test = test.with_name(f"test_{area}_{name}.py")  # pytest does not accept the same file name twice
    new = {
        root / "routes" / area / f"{name}.py": route_file(area, name, method, url, full_url, summary, public),
        root / "logic" / area / f"{name}.py": logic_file(name, summary, public),
        test: test_file(name, method, full_url, public),
    }
    for file in new:
        if file.exists():
            raise Problem(f"{file.relative_to(root).as_posix()} already exists")
    for layer in ("routes", "logic"):
        for package in (root / layer, root / layer / area):
            if not (package / "__init__.py").exists():
                new[package / "__init__.py"] = ""

    changed: dict[Path, str] = {}
    by_hand = []
    if area not in areas and f"routes.{area}" not in main_source:
        if (source := with_area(main_source, area)) is None:
            by_hand.append(f"Load the area routes.{area} in main.py, like the others")
        else:
            changed[main] = source
    if public:
        if (source := with_public(read_python(rules)[0], f"{area}/{name}")) is None:
            by_hand.append(f'Add "{area}/{name}" to PUBLIC_ROUTES in tests/test_route_files.py')
        else:
            changed[rules] = source
    for file, source in (new | changed).items():
        ast.parse(source, str(file))

    write_all(root, new, changed)
    done = [f"Created  {file.relative_to(root).as_posix()}" for file in new]
    done += [f"Changed  {file.relative_to(root).as_posix()}" for file in changed]
    return done + [f"BY HAND  {text}" for text in by_hand]


def write_all(root: Path, new: dict[Path, str], changed: dict[Path, str]) -> None:
    """Write everything or nothing."""
    before = {file: file.read_bytes() for file in changed}
    written: list[Path] = []
    folders: list[Path] = []
    try:
        for file, source in new.items():
            for folder in reversed([p for p in file.parents if p.is_relative_to(root) and not p.exists()]):
                folder.mkdir()
                folders.append(folder)
            with file.open("x", encoding="utf-8", newline="\n") as output:
                written.append(file)
                output.write(source)
        for file, source in changed.items():
            newline = "\r\n" if b"\r\n" in before[file] else "\n"
            file.write_text(source, encoding="utf-8", newline=newline)
    except BaseException:
        for file, content in before.items():
            file.write_bytes(content)
        for file in written:
            file.unlink()
        for folder in reversed(folders):
            folder.rmdir()
        raise


# --- questions


def ask(question: str, check: Callable[[str], str], default: str = "") -> str:
    while True:
        answer = input(f"{question}{f' [{default}]' if default else ''}: ").strip() or default
        try:
            return check(answer)
        except Problem as problem:
            print(f"  {problem}")


def yes_or_no(text: str) -> str:
    if text.lower() not in ("y", "yes", "n", "no"):
        raise Problem("Answer y or n")
    return text.lower()[0]


def main(arguments: list[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description="Creates a blank route. Without values, it asks for them.")
    parser.add_argument("area", nargs="?", help="folder of the route, such as loans. It is created if it is new")
    parser.add_argument("name", nargs="?", help="name of the route, such as register_return")
    parser.add_argument("--summary", help="what it does, in a few words. It appears in Swagger")
    parser.add_argument("--method", help="POST if it is not given")
    parser.add_argument("--url", help="the name of the route if it is not given, after the prefix of the area")
    parser.add_argument("--public", action="store_true", help="it does not need a token")
    options = parser.parse_args(arguments)
    try:
        if options.area and options.name and options.summary:
            name = checked_name(options.name)
            values = (
                checked_name(options.area),
                name,
                checked_method(options.method or "POST"),
                checked_url(options.url or name),
                checked_summary(options.summary),
                options.public,
            )
        elif not sys.stdin.isatty():
            parser.error("area, name and --summary are required when nobody can answer the questions")
        else:
            existing = sorted(p.name for p in (root / "routes").glob("*") if p.is_dir() and not p.name.startswith("_"))
            print(f"Areas: {', '.join(existing) or 'none yet'}")
            area = ask("Area, existing or new", checked_name, options.area or "")
            name = ask("Name of the route", checked_name, options.name or "")
            method = ask("Method", checked_method, options.method or "POST")
            url = ask("URL, after the prefix of the area", checked_url, options.url or f"/{name}")
            summary = ask("What does it do?", checked_summary, options.summary or "")
            public = ask("Can it be used without a token? y/n", yes_or_no, "y" if options.public else "n") == "y"
            values = (area, name, method, url, summary, public)
        print("\n".join(create(root, *values)))
    except Problem as problem:
        print(f"Nothing was changed. {problem}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nNothing was changed.", file=sys.stderr)
        return 1
    print(
        "\nNext: write the fields in routes/, the use case in logic/ and the rest of the tests, and run them all."
        "\nUntil then, test_no_blank_routes_are_left fails, so that a blank route does not reach production."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
