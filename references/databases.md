# SQL Server and PostgreSQL

Both have the same `Database.call`, so `routes/` and `logic/` are written the same way:

```python
rows = db.call("loans.register_loan", {"user_id": 7, "project_id": 1}, timeout=30)
```

It returns a list of dictionaries, or an empty list. If the database does not answer, takes too long or has no free connections, it raises `ServiceUnavailable` (503). Any other database error is unexpected: it goes to the log and the client receives a 500 without details.

## Set up

1. Copy `assets/databases/sqlserver/` or `assets/databases/postgresql/` to the project. Its folders match those of the project. Copy only one.
2. Install its packages and add `DATABASE_URL` to the settings, with a sample value in `.env.example`:

| | Packages | `DATABASE_URL` |
|---|---|---|
| SQL Server | `sqlalchemy`, `pyodbc`, and the ODBC driver of the system | `mssql+pyodbc://user:password@host:1433/name?driver=ODBC+Driver+18+for+SQL+Server` |
| PostgreSQL | `sqlalchemy`, `psycopg[binary]` | `postgresql+psycopg://user:password@host:5432/name` |

   Special characters in the password must be encoded, for example `@` as `%40`.
3. Open and close it with the application, in `main.py`:

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    open_database(settings.database_url)
    yield
    close_database()
```

4. Run `tests/test_database.py` with `TEST_DATABASE_URL` pointing to a database for tests only. It creates and deletes objects named `skill_*`. Never use a real database.

SQLAlchemy is used only to keep and check the connections, not as an ORM.

## Differences

| | SQL Server | PostgreSQL |
|---|---|---|
| What is called | A stored procedure: `EXEC` | A function that returns rows: `SELECT * FROM`. `CALL` on a procedure does not return a set of rows. |
| Parameter names | Without `@`: the client adds it | Exactly as in the function. If it uses a prefix, such as `p_user_id`, write it. |
| Transaction | The procedure controls it. If it changes several tables, it needs its own `BEGIN TRAN` and `COMMIT`. | Each call is one transaction. An error undoes everything. |
| Messages and several results | Skips messages and returns the first result with columns | Does not apply |
| Lists | Text separated by commas, or JSON | The same, or a list if the parameter is an array |

Every column of the result needs a name, and names must not repeat.

## Connections

- The defaults are 10 connections and up to 20 more, per process. Multiply by the number of processes, and keep the total below the limit of the server. PostgreSQL accepts 100 by default.
- Use a user of the database that can only run the procedures or functions that the API needs.
- For SQL Server, `TrustServerCertificate=yes` accepts any certificate. Use it only on a trusted network, or install a valid certificate.

## Existing projects

If the project already has its own data access, keep it. Changing the client is a separate change that needs approval.

Moving from one database to the other is not only changing the client: the procedures must be rewritten. `routes/` does not change, and `logic/` changes only if names or columns do.
