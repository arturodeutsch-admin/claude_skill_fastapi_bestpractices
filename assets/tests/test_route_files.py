"""Rules of the architecture. Adjust PUBLIC_ROUTES and ALLOWED to the project."""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
ROUTES = [file for file in sorted((ROOT / "routes").glob("*/*.py")) if not file.name.startswith("_")]

# Every public route is a decision: add it here on purpose, as "area/file".
PUBLIC_ROUTES: set[str] = set()

# What each layer may import from the project
ALLOWED = {
    "core": set(),
    "database": {"core"},
    "services": {"core"},
    "logic": {"core", "database", "services"},
    "routes": {"core", "database", "logic"},
}
FILES = [(layer, file) for layer in ALLOWED for file in sorted((ROOT / layer).rglob("*.py"))]


def imports(file: Path) -> set[str]:
    """Full name of everything the file imports: module, and module.name for "from module import name"."""
    names: set[str] = set()
    package = file.relative_to(ROOT).parent.parts
    for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            parts = list(package[: len(package) - node.level + 1]) if node.level else []
            module = ".".join([*parts, *([node.module] if node.module else [])])
            names |= {module} | {f"{module}.{alias.name}" for alias in node.names}
    return names


@pytest.mark.parametrize(("layer", "file"), FILES, ids=lambda value: getattr(value, "stem", value))
def test_layer_only_imports_the_ones_below(layer, file):
    used = {name.split(".")[0] for name in imports(file)} & ALLOWED.keys()
    assert used <= ALLOWED[layer] | {layer}
    if layer in ("logic", "database", "services"):
        assert "fastapi" not in {name.split(".")[0] for name in imports(file)}


@pytest.mark.parametrize("layer", ["routes", "logic"])
def test_files_do_not_import_each_other(layer):
    for file in (ROOT / layer).glob("*/*.py"):
        area = f"{layer}.{file.parent.name}"
        own = {name for name in imports(file) if name.startswith(f"{layer}.") and name != area}
        assert all(name.startswith(f"{area}._") for name in own), f"{file}: {own}"


def test_public_routes_are_the_expected_ones():
    public = set()
    for file in ROUTES:
        for node in ast.parse(file.read_text(encoding="utf-8")).body:
            names = [t.id for t in node.targets if isinstance(t, ast.Name)] if isinstance(node, ast.Assign) else []
            if "PUBLIC" in names and ast.literal_eval(node.value) is True:
                public.add(f"{file.parent.name}/{file.stem}")
    assert public == PUBLIC_ROUTES


def test_every_area_is_loaded():
    """A folder that main.py does not load would be a route that does not exist, without any error."""
    loaded = {name.split(".")[1] for name in imports(ROOT / "main.py") if name.startswith("routes.")}
    assert {file.parent.name for file in ROUTES} <= loaded


def test_no_blank_routes_are_left():
    """new_route.py creates them. Write the use case, or delete the files of the route."""
    blank = []
    for file in (ROOT / "logic").rglob("*.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Raise) and "NotImplementedError" in ast.dump(node):
                blank.append(file.relative_to(ROOT).as_posix())
    assert blank == []
