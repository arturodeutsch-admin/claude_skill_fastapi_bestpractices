"""Data access for SQL Server: calls stored procedures. Packages: sqlalchemy, pyodbc."""

import logging
import re
from collections.abc import Mapping
from typing import Any

import pyodbc
from sqlalchemy import create_engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.exc import TimeoutError as PoolTimeout

from core.errors import ServiceUnavailable

logger = logging.getLogger(__name__)

NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
# No connection, timeout, or chosen as the victim of a deadlock
UNAVAILABLE = ("08", "HYT", "40001")


class Database:
    """url: mssql+pyodbc://user:password@host:1433/name?driver=ODBC+Driver+18+for+SQL+Server"""

    def __init__(self, url: str, *, pool_size: int = 10, max_overflow: int = 20, pool_timeout: float = 5) -> None:
        self._engine = create_engine(
            url,
            pool_size=pool_size,
            max_overflow=max_overflow,
            pool_timeout=pool_timeout,
            pool_pre_ping=True,
            pool_recycle=1800,
            # autocommit: each procedure controls its own transaction, and may undo it and return an error code.
            connect_args={"autocommit": True, "timeout": 5},
        )

    def call(self, name: str, params: Mapping[str, Any] | None = None, *, timeout: int = 30) -> list[dict[str, Any]]:
        """Run a procedure ("dbo.register_loan") and return the rows of its first result with columns."""
        params = params or {}
        target = ".".join(f"[{_checked(part)}]" for part in name.split("."))
        sql = f"EXEC {target} " + ", ".join(f"@{_checked(key)} = ?" for key in params)
        try:
            connection = self._engine.raw_connection()
        except (DBAPIError, pyodbc.Error, PoolTimeout) as exc:
            raise _translated(name, exc) from exc
        try:
            connection.driver_connection.timeout = timeout
            cursor = connection.cursor()
            cursor.execute(sql, *params.values())
            rows = _first_rows(cursor)
            cursor.close()
        except BaseException as exc:
            connection.invalidate()  # its state is unknown: do not give it to another request
            if isinstance(exc, pyodbc.Error):
                raise _translated(name, exc) from exc
            raise
        finally:
            connection.close()
        return rows

    def close(self) -> None:
        self._engine.dispose()


def _first_rows(cursor: Any) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] | None = None
    while True:
        if rows is None and cursor.description:
            columns = [column[0] for column in cursor.description]
            rows = [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]
        # Read to the end: an error after the first result is only reported here.
        if not cursor.nextset():
            return rows or []


def _translated(name: str, exc: Exception) -> Exception:
    original = getattr(exc, "orig", None) or exc
    state = str(original.args[0]) if original.args else ""
    if isinstance(exc, PoolTimeout) or state.startswith(UNAVAILABLE):
        logger.error("Database unavailable in %s: %s", name, state or type(exc).__name__)
        return ServiceUnavailable("The database is not available. Try again later.")
    return exc


def _checked(name: str) -> str:
    if not NAME.fullmatch(name):
        raise ValueError(f"Invalid database name: {name!r}")
    return name


_database: Database | None = None


def open_database(url: str) -> None:
    """Call it once when the application starts."""
    global _database
    _database = Database(url)


def close_database() -> None:
    global _database
    if _database:
        _database.close()
    _database = None


def get_database() -> Database:
    if _database is None:
        raise RuntimeError("open_database was not called")
    return _database
