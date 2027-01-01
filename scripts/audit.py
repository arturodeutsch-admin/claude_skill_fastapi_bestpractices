"""Audit of an existing FastAPI project: facts from its code, and an HTML report of the findings.

    python scripts/audit.py inspect /path/of/the/project
    python scripts/audit.py report audit_v2.json --previous audit_v1.json

`inspect` only reads: it does not import or run the project, and does not open .env files. `report` writes the page next
to the JSON file. The format of that file is in references/audit.md. It needs Python 3.10 or later, without packages.
"""

import argparse
import ast
import html
import json
import re
import sys
from collections import Counter
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent / "SKILL.md"
METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "api_route", "websocket"}
BLOCKING = {"pyodbc", "pymssql", "psycopg2", "psycopg", "requests", "smtplib", "ftplib", "paramiko"}
SKIPPED = {"venv", "env", "node_modules", "site-packages", "build", "dist", "__pycache__"}
SQL = re.compile(r"^\s*(SELECT\s.+\sFROM|INSERT\s+INTO|UPDATE\s.+\sSET|DELETE\s+FROM|EXEC(UTE)?\s)", re.I | re.S)

RISKS = ("high", "medium", "low")
STATUSES = ("open", "fixed", "accepted", "elsewhere")
EVIDENCE = ("tested", "read", "reported")
ANSWERS = ("yes", "partly", "no", "not applicable")
TEXTS = ("title", "files", "problem", "confirmed", "fix", "clients")
SECRETS = {
    "a token": r"eyJ[\w-]{10,}\.[\w-]{10,}",
    "a private key": r"-----BEGIN [A-Z ]*PRIVATE KEY",
    "a password in an address": r"\w+://[^\s:/@]*:[^\s:/@]+@",
    "a password": r"(?i)\b(password|passwd|pwd|secret|api_?key)\s*[=:]\s*[\"']?[^\s\"'<>`,.;]{6,}",
    "a password hash": r"\$(2[aby]|argon2\w*)\$|\b[0-9a-fA-F]{32}\b|\b[0-9a-fA-F]{64}\b",
}


class Problem(Exception):
    """Something to correct before the report can be written."""


# --- inspect


def python_files(root: Path) -> list[Path]:
    def own(file: Path) -> bool:
        return not any(part in SKIPPED or part.startswith(".") for part in file.relative_to(root).parts)

    return sorted(file for file in root.rglob("*.py") if own(file))


def routes_of(tree: ast.Module) -> list[tuple[int, str, str, ast.AST]]:
    """Line, method, URL and node of each route: @router.post("/x"), or the form Route("x", ...) of this skill."""
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            for call in node.decorator_list:
                if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr in METHODS:
                    found.append((node.lineno, call.func.attr.upper(), first_text(call, "path"), node))
        elif isinstance(node, ast.Call) and node.args:
            if getattr(node.func, "id", "") == "Route" or getattr(node.func, "attr", "") == "add_api_route":
                values = {k.arg: getattr(k.value, "value", "") for k in node.keywords}
                url = first_text(node, "path") + (" (auth=False)" if values.get("auth") is False else "")
                found.append((node.lineno, str(values.get("method", "POST or its default")), url, node))
    return found


def first_text(call: ast.Call, name: str) -> str:
    value = next((k.value for k in call.keywords if k.arg == name), call.args[0] if call.args else None)
    return str(value.value) if isinstance(value, ast.Constant) else "(not a fixed text)"


def inspect(root: Path) -> str:
    """Facts to start from. Each one has to be confirmed in the code before it is a finding."""
    files = python_files(root)
    if not files:
        raise Problem(f"There are no Python files in {root}")
    routes, several, sql, blocking, unread = [], [], [], [], []
    lines: Counter[str] = Counter()
    for file in files:
        name = file.relative_to(root).as_posix()
        try:
            source = file.read_text(encoding="utf-8-sig")
            tree = ast.parse(source)
        except (SyntaxError, UnicodeDecodeError, ValueError) as error:
            unread.append(f"{name}: {type(error).__name__}")
            continue
        lines[name] = len(source.splitlines())
        if "tests" in file.relative_to(root).parts or file.name.startswith("test_"):
            continue
        own = routes_of(tree)
        routes += [f"{method} {url}  {name}:{line}" for line, method, url, _ in own]
        if len(own) > 1:
            several.append(f"{name}: {len(own)}")
        modules = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        modules |= {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        if used := modules & BLOCKING:
            blocking += [
                f"{name}:{line} {node.name} ({', '.join(sorted(used))})"
                for line, _, _, node in own
                if isinstance(node, ast.AsyncFunctionDef)
            ]
        if own:
            sql += [
                f"{name}:{node.lineno}"
                for node in ast.walk(tree)
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and SQL.match(node.value)
            ]
    folders = Counter(name.split("/")[0] + "/" if "/" in name else "(main folder)" for name in lines)
    present = [
        n for n in ("requirements.txt", "pyproject.toml", "uv.lock", "poetry.lock", "Dockerfile") if (root / n).exists()
    ]
    present += [
        n for n in (".github/workflows", ".gitlab-ci.yml", "ecosystem.config.js", "tests") if (root / n).exists()
    ]
    parts = {
        "Python files by folder": [f"{folder} {count}" for folder, count in folders.most_common()],
        "Largest files, in lines": [f"{name} {count}" for name, count in lines.most_common(10)],
        "Present": present,
        "Routes": routes,
        "Files with more than one route": several,
        "SQL in files with routes": sql,
        "async routes in files that import a blocking library": blocking,
        "Files that could not be read": unread,
    }
    text = [f"Facts of {root.name}. They are a start: confirm each one in the code."]
    for title, items in parts.items():
        text += ["", f"{title}: {len(items)}", *(f"  {item}" for item in items)]
    if not routes:
        text += [
            "",
            "No routes with a known form, such as @router.post(...). Look for the project's own way to register them.",
        ]
    return "\n".join(text)


# --- check of the findings


def skill_rules() -> list[str]:
    section = SKILL.read_text(encoding="utf-8").split("\n## Rules\n")[1].split("\n## ")[0]
    return re.findall(r"^\d+\. \*\*(.+?)\*\*", section, re.M)


def texts(value: object, where: str = "") -> list[tuple[str, str]]:
    if isinstance(value, str):
        return [(where, value)]
    items = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()
    return [found for key, item in items for found in texts(item, f"{where}.{key}".strip("."))]


def check(audit: dict, previous: list[dict], rules: list[str]) -> None:
    """All the problems at once, without writing the secrets that it finds."""
    wrong = [f"{key} is missing" for key in ("project", "version", "date", "reviewed", "summary") if not audit.get(key)]
    findings = audit.get("findings", [])
    ids = [finding.get("id") for finding in findings]
    wrong += [f"finding {number} appears twice" for number, times in Counter(ids).items() if times > 1]
    for finding in findings:
        name = f"finding {finding.get('id')}"
        status = finding.get("status")
        if not isinstance(finding.get("id"), int):
            wrong.append(f"{name}: id must be a number")
        for key, valid in (("risk", RISKS), ("status", STATUSES)):
            if finding.get(key) not in valid:
                wrong.append(f"{name}: {key} must be one of {', '.join(valid)}")
        if status == "open":
            wrong += [f"{name}: {key} is missing" for key in TEXTS if not finding.get(key)]
            if finding.get("evidence") not in EVIDENCE:
                wrong.append(f"{name}: evidence must be one of {', '.join(EVIDENCE)}")
            if finding.get("effort") not in ("small", "medium", "large"):
                wrong.append(f"{name}: effort must be small, medium or large")
        elif not finding.get("title") or not finding.get("now"):
            wrong.append(f"{name}: title and now are required when it is not open")
    answers = audit.get("rules", [])
    if len(answers) != len(rules):
        wrong.append(f"rules must have {len(rules)} answers, in the order of SKILL.md. It has {len(answers)}")
    for number, answer in enumerate(answers, 1):
        if answer.get("followed") not in ANSWERS or not answer.get("detail"):
            wrong.append(f"rule {number}: detail is required, and followed must be one of {', '.join(ANSWERS)}")
    versions = [earlier.get("version") for earlier in previous] + [audit.get("version")]
    if not all(isinstance(v, int) for v in versions) or versions != sorted(set(versions)):
        wrong.append("the versions must be numbers, from the oldest to the newest")
    # A finding cannot disappear: it is fixed, accepted or handled elsewhere
    for earlier in previous:
        for finding in earlier["findings"]:
            if finding["id"] not in ids:
                number, version = finding["id"], earlier["version"]
                wrong.append(f"finding {number} of version {version} is missing. Keep it with its status")
    for where, text in texts(audit):
        wrong += [
            f"{where}: it seems to contain {name}. Remove it" for name, form in SECRETS.items() if re.search(form, text)
        ]
    if wrong:
        raise Problem("\n".join(f"- {line}" for line in dict.fromkeys(wrong)))


# --- page

CSS = """
:root{--bg:#f6f7f8;--card:#fff;--ink:#1b2430;--mut:#5b6775;--line:#dde2e7;--acc:#0b6b74;--code:#eef2f4;--hi:#a12622;--hibg:#fbe9e7;--me:#8a4a00;--mebg:#fdf0e2;--lo:#1f5f3a;--lobg:#e5f4ea}
@media(prefers-color-scheme:dark){:root{--bg:#12171c;--card:#1a2128;--ink:#e4e9ee;--mut:#9aa7b4;--line:#2d3741;--acc:#5fc3cc;--code:#232c35;--hi:#ffaca4;--hibg:#43201e;--me:#ffbe85;--mebg:#3b2716;--lo:#8fdcab;--lobg:#183324}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 "Segoe UI",system-ui,sans-serif}
main{max-width:920px;margin:auto;padding:36px 20px 64px}
h1{margin:0 0 4px;font-size:30px}h2{margin:44px 0 12px;font-size:22px}h3{margin:0;font-size:17px}
.lead,.src{color:var(--mut)}.src{font-size:14px;margin:4px 0 8px;overflow-wrap:anywhere}
code{font-family:Consolas,Menlo,monospace;font-size:.9em;background:var(--code);padding:1px 5px;border-radius:4px;overflow-wrap:anywhere}
article{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:18px 20px;margin:0 0 14px}
article p{margin:8px 0}.head{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap}
.t,.new{font-size:12.5px;font-weight:600;padding:2px 8px;border-radius:4px;white-space:nowrap}
.hi{color:var(--hi);background:var(--hibg)}.me{color:var(--me);background:var(--mebg)}.lo{color:var(--lo);background:var(--lobg)}
.new{color:var(--acc);border:1px solid var(--acc);padding:1px 7px}
.wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:15px}
th,td{text-align:left;padding:9px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--mut);font-weight:600}a{color:var(--acc)}li{margin:5px 0}
@media print{article{break-inside:avoid}}
"""
COLOURS = {"high": "hi", "medium": "me", "low": "lo", "yes": "lo", "partly": "me", "no": "hi"}


def inline(text: object) -> str:
    """Safe HTML, with `code` and **bold**."""
    safe = re.sub(r"`([^`]+)`", r"<code>\1</code>", html.escape(str(text)))
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", safe)


def tag(value: str) -> str:
    return f'<span class="t {COLOURS.get(value, "")}">{html.escape(value.capitalize())}</span>'


def table(header: list[str], rows: list[list[str]]) -> str:
    """The cells are already HTML."""
    head = "".join(f"<th>{cell}</th>" for cell in header)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>\n" for row in rows)
    return f'<div class="wrap"><table><tr>{head}</tr>\n{body}</table></div>'


def plural(number: int, one: str, many: str) -> str:
    return f"{number} {one if number == 1 else many}"


def progress(audits: list[dict]) -> str:
    def count(audit: dict, **wanted: str) -> str:
        return str(sum(all(f[key] == value for key, value in wanted.items()) for f in audit["findings"]))

    def followed(audit: dict) -> str:
        applied = [r["followed"] for r in audit["rules"] if r["followed"] != "not applicable"]
        return f"{applied.count('yes')} of {len(applied)}"

    rows = [[f"{risk.capitalize()}, open", *(count(a, status="open", risk=risk) for a in audits)] for risk in RISKS]
    rows.append(["<strong>Total open</strong>", *(count(a, status="open") for a in audits)])
    names = {"fixed": "Fixed so far", "elsewhere": "Handled elsewhere", "accepted": "Accepted as it is"}
    for status, title in names.items():
        row = [count(a, status=status) for a in audits]
        if set(row) != {"0"}:
            rows.append([title, *row])
    rows.append(["Rules followed", *(followed(a) for a in audits)])
    for name in dict.fromkeys(name for a in audits for name in a.get("measures", {})):
        rows.append([inline(name), *(inline(a.get("measures", {}).get(name, "")) for a in audits)])
    return table(["", *(f"Version {a['version']}" for a in audits)], rows)


def page(audit: dict, previous: list[dict], rules: list[str]) -> str:
    known = {f["id"] for earlier in previous for f in earlier["findings"]}
    before = {f["id"]: f["status"] for f in previous[-1]["findings"]} if previous else {}
    ordered = sorted(audit["findings"], key=lambda f: RISKS.index(f["risk"]))  # it keeps the order within each risk
    opened = [f for f in ordered if f["status"] == "open"]

    def mark(finding: dict) -> str:
        if previous and finding["id"] not in known:
            return ' <span class="new">New</span>'
        if finding["status"] == "open" and before.get(finding["id"], "open") != "open":
            return ' <span class="new">Open again</span>'
        changed = previous and finding["status"] != before.get(finding["id"])
        return f' <span class="new">Since version {previous[-1]["version"]}</span>' if changed else ""

    counts = ", ".join(f"{sum(f['risk'] == risk for f in opened)} {risk}" for risk in RISKS)
    title = f"{audit['project']} audit, version {audit['version']}"
    out = [
        f"<h1>{html.escape(title)}</h1>",
        f'<p class="lead">{inline(audit["reviewed"])} {inline(audit["date"])}.</p>',
        *(f"<p>{inline(text)}</p>" for text in audit["summary"]),
        f"<p><strong>{plural(len(opened), 'finding is open', 'findings are open')}</strong>: {counts}.</p>",
    ]
    if previous:
        out += ["<h2>Progress</h2>", progress([*previous, audit])]
    elif audit.get("measures"):
        out += ["<h2>In numbers</h2>", table(["", ""], [[inline(k), inline(v)] for k, v in audit["measures"].items()])]
    if opened:
        link = '<a href="#f{id}">{title}</a>{mark}'
        rows = [
            [
                str(f["id"]),
                link.format(id=f["id"], title=inline(f["title"]), mark=mark(f)),
                tag(f["risk"]),
                f["evidence"].capitalize(),
                f["effort"].capitalize(),
            ]
            for f in opened
        ]
        out += ["<h2>What is open</h2>", table(["#", "Finding", "Risk", "Evidence", "Effort"], rows)]
        out.append(
            '<p class="src">Tested: seen while running the code. Read: seen in the code. Reported: told by someone, or'
            " seen in a log. Effort is relative.</p>"
        )
    if audit.get("order"):
        out += ["<h2>Suggested order</h2>", "<ol>", *(f"<li>{inline(text)}</li>" for text in audit["order"]), "</ol>"]
    for status, heading in (
        ("fixed", "What was fixed"),
        ("elsewhere", "Handled elsewhere"),
        ("accepted", "Accepted as it is"),
    ):
        if chosen := [f for f in ordered if f["status"] == status]:
            rows = [[str(f["id"]), inline(f["title"]) + mark(f), tag(f["risk"]), inline(f["now"])] for f in chosen]
            out += [f"<h2>{heading}</h2>", table(["#", "Finding", "Risk", "Now"], rows)]
    rows = [
        [str(number), inline(rule), tag(answer["followed"]), inline(answer["detail"])]
        for number, (rule, answer) in enumerate(zip(rules, audit["rules"], strict=True), 1)
    ]
    out += [f"<h2>The {len(rules)} rules</h2>", table(["#", "Rule", "Followed", "In this project"], rows)]
    if opened:
        out.append("<h2>Open findings in detail</h2>")
    for f in opened:
        head = f"<h3>{f['id']}. {inline(f['title'])}</h3>{tag(f['risk'])}{mark(f)}"
        out += [
            f'<article id="f{f["id"]}"><div class="head">{head}</div>',
            f'<p class="src">{inline(f["files"])}</p><p>{inline(f["problem"])}</p>',
            f"<p><strong>Confirmed:</strong> {inline(f['confirmed'])}</p>",
            f"<p><strong>Fix:</strong> {inline(f['fix'])}</p>",
            f'<p class="src">Would clients notice? {inline(f["clients"])} Effort: {f["effort"]}.</p></article>',
        ]
    for key, heading in (("good", "What should stay as it is"), ("not_checked", "What was not checked")):
        if audit.get(key):
            out += [f"<h2>{heading}</h2>", "<ul>", *(f"<li>{inline(text)}</li>" for text in audit[key]), "</ul>"]
    if audit.get("checked"):
        rows = [[inline(name), inline(text)] for name, text in audit["checked"].items()]
        out += ["<h2>How it was checked</h2>", table(["", ""], rows)]
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        f"<title>{html.escape(title)}</title>\n<style>{CSS}</style></head><body><main>\n"
        + "\n".join(out)
        + "\n</main></body></html>\n"
    )


def report(file: Path, previous: list[Path], replace: bool) -> Path:
    audits = []
    for source in [*previous, file]:
        try:
            audits.append(json.loads(source.read_text(encoding="utf-8")))
        except (OSError, ValueError) as error:
            raise Problem(f"{source} could not be read: {error}") from None
    *earlier, audit = audits
    rules = skill_rules()
    check(audit, earlier, rules)
    output = file.with_suffix(".html")
    if output.exists() and not replace:
        raise Problem(f"{output} already exists. Use another version, or --replace to write it again")
    output.write_text(page(audit, earlier, rules), encoding="utf-8", newline="\n")
    return output


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit of an existing FastAPI project")
    commands = parser.add_subparsers(dest="command", required=True)
    facts = commands.add_parser("inspect", help="facts of the code, without running it")
    facts.add_argument("project", type=Path)
    build = commands.add_parser("report", help="HTML page from the file of findings")
    build.add_argument("file", type=Path)
    build.add_argument("--previous", type=Path, nargs="+", default=[], help="earlier files, from the oldest")
    build.add_argument("--replace", action="store_true", help="write the page again if it exists")
    options = parser.parse_args(arguments)
    try:
        if options.command == "inspect":
            print(inspect(options.project.resolve()))
        else:
            print(report(options.file, options.previous, options.replace))
    except Problem as problem:
        print(f"Nothing was written.\n{problem}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
