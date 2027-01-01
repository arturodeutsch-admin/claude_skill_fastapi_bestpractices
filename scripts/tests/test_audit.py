"""The report counts well, does not lose findings and does not show secrets. Run: pytest scripts/tests"""

import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import audit  # noqa: E402

RULES = audit.skill_rules()
FINDING = {
    "id": 1,
    "title": "Require a token in `register`",
    "risk": "high",
    "status": "open",
    "evidence": "tested",
    "effort": "small",
    "files": "routes/loans.py:12",
    "problem": "Anyone can record a loan <script>alert(1)</script>.",
    "confirmed": "It answered 200 without a token.",
    "fix": "Add the token.",
    "clients": "Yes, those that do not send it.",
}
FIRST = {
    "project": "Demo",
    "version": 1,
    "date": "1 January 2027",
    "reviewed": "Branch `main`.",
    "summary": ["**One** problem is urgent."],
    "measures": {"Tests": 10},
    "rules": [{"followed": "yes", "detail": "Seen."}] * len(RULES),
    "findings": [FINDING, FINDING | {"id": 2, "title": "Close Swagger", "risk": "low"}],
}


@pytest.fixture
def write(tmp_path):
    def save(name: str, content: dict) -> Path:
        file = tmp_path / f"{name}.json"
        file.write_text(json.dumps(content), encoding="utf-8")
        return file

    return save


def second() -> dict:
    later = copy.deepcopy(FIRST) | {"version": 2}
    later["findings"][0] |= {"status": "fixed", "now": "It needs a token."}
    later["findings"].append(FINDING | {"id": 3, "title": "Limit the size", "risk": "medium"})
    return later


def test_rules_come_from_the_skill():
    assert len(RULES) >= 11 and RULES[0] == "One route, one file"


def test_first_report(write):
    file = write("v1", FIRST)
    assert audit.main(["report", str(file)]) == 0
    text = file.with_suffix(".html").read_text(encoding="utf-8")
    assert "2 findings are open</strong>: 1 high, 0 medium, 1 low." in text
    assert "<script>" not in text and "<code>register</code>" in text
    assert "Progress" not in text and "New</span>" not in text
    assert audit.main(["report", str(file)]) == 1  # it does not write over a report
    assert audit.main(["report", str(file), "--replace"]) == 0


def test_progress(write):
    file = write("v2", second())
    assert audit.main(["report", str(file), "--previous", str(write("v1", FIRST))]) == 0
    text = file.with_suffix(".html").read_text(encoding="utf-8")
    assert "<td><strong>Total open</strong></td><td>2</td><td>2</td>" in text
    assert "<td>Fixed so far</td><td>0</td><td>1</td>" in text
    assert text.count('class="new">New<') == 2  # finding 3, in the table and in its detail
    assert text.count("Since version 1") == 1 and 'id="f1"' not in text


def test_a_finding_opened_again_is_marked(write):
    third = second() | {"version": 3}
    third["findings"][0] = FINDING
    file = write("v3", third)
    assert audit.main(["report", str(file), "--previous", str(write("v1", FIRST)), str(write("v2", second()))]) == 0
    assert "Open again" in file.with_suffix(".html").read_text(encoding="utf-8")


def broken(change) -> dict:
    content = second()
    change(content)
    return content


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda a: a["findings"].pop(0), "finding 1 of version 1 is missing"),
        (lambda a: a["findings"][1].pop("fix"), "finding 2: fix is missing"),
        (lambda a: a["findings"][0].pop("now"), "finding 1: title and now"),
        (lambda a: a["findings"][1].update(risk="urgent"), "finding 2: risk"),
        (lambda a: a["findings"][1].update(id=3), "finding 3 appears twice"),
        (lambda a: a["rules"].pop(), "rules must have"),
        (lambda a: a.update(version=1), "the versions"),
        (lambda a: a["summary"].append("postgresql://app:hunter22@host/db"), "a password in an address"),
        (lambda a: a["findings"][1].update(problem="PASSWORD=hunter22"), "a password"),
    ],
)
def test_wrong_files_are_not_written(write, capsys, change, message):
    file = write("v2", broken(change))
    assert audit.main(["report", str(file), "--previous", str(write("v1", FIRST))]) == 1
    error = capsys.readouterr().err
    assert message in error and "hunter22" not in error
    assert not file.with_suffix(".html").exists()


def test_inspect_reads_without_running(tmp_path, capsys):
    files = {
        "main.py": "raise SystemExit('it was run')\n",
        "api/loans.py": "import pyodbc\n@app.post('/loans')\nasync def a(): db.execute('SELECT 1 FROM t')\n"
        "@app.get(path='/loans')\ndef b(): ...\n",
        "api/labels.py": "route = Route('print', run, auth=False)\n",
        ".venv/lib/x.py": "@app.get('/other')\ndef c(): ...\n",
        "old.py": "print 'python 2'\n",
        ".env": "PASSWORD=hunter22\n",
    }
    for name, source in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(source, encoding="utf-8")
    assert audit.main(["inspect", str(tmp_path)]) == 0
    text = capsys.readouterr().out
    assert "POST /loans  api/loans.py:3" in text and "GET /loans  api/loans.py:5" in text
    assert "print (auth=False)  api/labels.py:1" in text and "Routes: 3" in text
    assert "Files with more than one route: 1" in text and "SQL in files with routes: 1" in text
    assert "blocking library: 1" in text and "old.py: SyntaxError" in text
    assert "hunter22" not in text and "/other" not in text
