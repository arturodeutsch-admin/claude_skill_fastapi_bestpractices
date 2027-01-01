"""new_route.py creates routes that load, and never leaves the project half changed."""

import ast
from pathlib import Path

import pytest

import new_route

MAIN = """from fastapi import FastAPI

import routes.loans
from core.route_loader import load_area
from core.security import require_user

app = FastAPI()
app.include_router(load_area(routes.loans, prefix="/v1/loans", require_user=require_user))
"""
RULES = "PUBLIC_ROUTES: set[str] = set()\n"
LOAN = '@router.post("/register")\ndef register_loan(): ...\n'


@pytest.fixture
def project(tmp_path) -> Path:
    files = {"main.py": MAIN, "tests/test_route_files.py": RULES, "routes/loans/register_loan.py": LOAN}
    files |= dict.fromkeys(["routes/__init__.py", "logic/__init__.py", "routes/loans/__init__.py"], "")
    for name, source in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(source, encoding="utf-8", newline="\n")
    return tmp_path


def content(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def run(root: Path, *arguments: str) -> int:
    return new_route.main([*arguments, *([] if "--summary" in arguments else ["--summary", "Does a thing"])], root)


def test_route_in_an_existing_area(project):
    before = content(project)
    assert run(project, "loans", "RegisterReturn") == 0
    after = content(project)
    assert set(after) - set(before) == {
        "logic/loans/__init__.py",
        "logic/loans/register_return.py",
        "routes/loans/register_return.py",
        "tests/loans/test_register_return.py",
    }
    assert {name: after[name] for name in before} == before  # no other file changed
    assert b'"/v1/loans/register_return"' in after["tests/loans/test_register_return.py"]


def test_new_area_is_loaded_in_order(project):
    assert run(project, "billing", "send_invoice") == 0
    assert run(project, "users", "list_users", "--method", "get") == 0
    source = (project / "main.py").read_text(encoding="utf-8")
    assert "import routes.billing\nimport routes.loans\nimport routes.users\n" in source
    assert list(new_route.loaded_areas(ast.parse(source))) == ["loans", "billing", "users"]


def test_first_area_of_a_project(project):
    lines = [line for line in MAIN.splitlines() if "routes.loans" not in line]
    (project / "main.py").write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert run(project, "billing", "send_invoice") == 0
    assert set(new_route.loaded_areas(ast.parse((project / "main.py").read_text(encoding="utf-8")))) == {"billing"}


def test_public_route_is_added_to_the_list(project):
    assert run(project, "loans", "status", "--method", "GET", "--public") == 0
    assert run(project, "loans", "about", "--method", "GET", "--public") == 0
    [node] = ast.parse((project / "tests/test_route_files.py").read_text(encoding="utf-8")).body
    assert ast.literal_eval(node.value) == {"loans/status", "loans/about"}
    assert "PUBLIC = True" in (project / "routes/loans/status.py").read_text(encoding="utf-8")


def test_says_what_it_could_not_change(project, capsys):
    (project / "main.py").write_text("app = make_app()\n", encoding="utf-8")
    (project / "tests/test_route_files.py").write_text('PUBLIC_ROUTES = {\n    "a/b",  # why\n}\n', encoding="utf-8")
    assert run(project, "billing", "status", "--public") == 0
    assert capsys.readouterr().out.count("BY HAND") == 2
    assert (project / "main.py").read_text(encoding="utf-8") == "app = make_app()\n"


@pytest.mark.parametrize(
    "arguments",
    [
        ("loans", "register_loan"),
        ("loans", "other", "--url", "/REGISTER"),
        ("loans", "class"),
        ("loans", "list"),
        ("loans", "user"),
        ("../loans", "x1"),
        ("loans", "../../x1"),
        ("loans", "préstamo"),
        ("loans", "x1", "--method", "SEND"),
        ("loans", "x1", "--url", '/a"b'),
        ("loans", "x1", "--summary", "One"),
    ],
)
def test_wrong_values_change_nothing(project, arguments, capsys):
    before = content(project)
    assert run(project, *arguments) == 1
    assert content(project) == before and "Nothing was changed" in capsys.readouterr().err


def test_a_failure_leaves_the_project_as_it_was(project, monkeypatch):
    before, folders = content(project), sorted(project.rglob("*"))
    write_text = Path.write_text

    def full_disk(self, *args, **kwargs):
        if self.name == "test_route_files.py":
            raise OSError("disk full")
        return write_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", full_disk)
    with pytest.raises(OSError):
        run(project, "billing", "status", "--public")
    monkeypatch.undo()
    assert content(project) == before and sorted(project.rglob("*")) == folders


def test_asks_until_the_answer_is_valid(project, monkeypatch):
    answers = iter(["loans", "class", "close loan", "", "", "", "Closes a loan", "maybe", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    assert new_route.main([], project) == 0
    assert '"/close_loan"' in (project / "routes/loans/close_loan.py").read_text(encoding="utf-8")


def test_same_name_in_two_areas(project):
    assert run(project, "loans", "history") == 0
    assert run(project, "users", "history") == 0
    assert (project / "tests/users/test_users_history.py").exists()
