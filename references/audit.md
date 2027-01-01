# Audit of an existing project

Author: Arturo Deutsch

The result is an HTML page with the findings, and a JSON file with the same content. The JSON of one version is compared with the next one, to show the progress.

## Before starting

- **Read only.** Do not change the project, run its procedures, or open `.env` files. Permission to audit is not permission to fix.
- **Ask where to save the report.** The best place is outside the repository: the page describes weak points. If it goes inside, leave it out of git.
- Ask what is already in production, who uses the API and what cannot change, if the project does not say it.
- Look for an earlier audit. If there is one, this is the next version: read it first.

## Steps

`<skill>` is the folder of this skill.

1. **Get the facts:** `python <skill>/scripts/audit.py inspect <project>`. It lists the routes, the files with several routes, the SQL outside its layer and other facts. It only recognises common forms, so an empty list proves nothing. Confirm each fact in the code.
2. **Review** with the checklist in [review.md](review.md), and answer each rule of `SKILL.md`. Also check that `new_route.py` exists and that no blank route was left.
3. **Confirm the important findings** by running a copy of the app with simulated services. Never use the real database, e-mail or devices for this.
4. **Write the findings** in `audit_v1.json`, with the format below.
5. **Create the page:** `python <skill>/scripts/audit.py report audit_v1.json`. It writes `audit_v1.html` in the same folder. If something is missing or looks like a password, it says what to correct and writes nothing. It recognises only common forms of secrets, so read the page before sharing it.
6. **Tell the user** the urgent findings and what was not checked. Ask which ones to fix.

## The next version

Copy the JSON as `audit_v2.json`, change `version` and `date`, and check each finding again in the current code. Then:

```bash
python <skill>/scripts/audit.py report audit_v2.json --previous audit_v1.json
```

With more versions, give all the earlier files, from the oldest. The page then has a table of progress, and marks what is new, what changed and what was opened again.

- **Keep the number of each finding.** New ones take the next free number.
- **Do not delete findings.** Change their `status`, or the script does not write the page.
- Mark one as `fixed` only after seeing the fix in the code or in a test, and say in `now` what happens today. If it is fixed but not in production, say so.

## Format

```json
{
  "project": "Loans API",
  "version": 1,
  "date": "1 January 2027",
  "reviewed": "Branch `main`, version 1.4.0.",
  "summary": ["**Two routes write without a token.** The rest of the access rules are right."],
  "measures": {"Routes that need a token": 41, "Project tests": 455},
  "rules": [{"followed": "no", "detail": "`routes/loans.py` has 12 routes."}],
  "findings": [
    {
      "id": 1,
      "title": "Require a token in `register`",
      "risk": "high",
      "status": "open",
      "evidence": "tested",
      "effort": "small",
      "files": "routes/loans.py:12",
      "problem": "Anyone who reaches the API can record a loan.",
      "confirmed": "With a simulated database, it answered 200 without a token.",
      "fix": "Ask for the token. First check that all the apps send it.",
      "clients": "Yes, those that do not send the token."
    }
  ],
  "order": ["**Close the route:** 1."],
  "good": ["Values always reach SQL as parameters."],
  "checked": {"Project tests": "455 passed."},
  "not_checked": ["The stored procedures and the production server."]
}
```

| Field | Values |
|---|---|
| `rules` | One answer for each rule of `SKILL.md`, in the same order. `followed`: `yes`, `partly`, `no` or `not applicable` |
| `risk` | `high`, `medium` or `low`. Within each risk, the page keeps the order of the file |
| `status` | `open`, `fixed`, `accepted` (it will stay as it is) or `elsewhere` (someone else handles it). All except `open` need `now` |
| `evidence` | `tested`, `read` or `reported` (someone said it, or it was in a log) |
| `effort` | `small`, `medium` or `large` |

`measures`, `order`, `good`, `checked` and `not_checked` are optional. The texts accept `` `code` `` and `**bold**`.

## How to write it

- Short sentences about what can happen, not about the theory. One problem for each finding.
- **Do not call something confirmed if it was only read.** Say what was not checked.
- Do not copy passwords, tokens, personal data or real records, not even as evidence.
- A difference with this skill is not a risk by itself. Explain its consequence, or leave it only in the table of rules.

## After the audit

Fix one group at a time, in a new branch and after approval. To give each route its own file, follow [route-files.md](route-files.md#splitting-an-existing-project) as a separate change.
