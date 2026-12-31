"""Data access for PostgreSQL: calls functions that return rows. Packages: sqlalchemy, psycopg[binary]."""

import logging
import re
from collections.abc import Mapping
from typing import Any

import psycopg
from sqlalchemy import create_engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.exc import TimeoutError as PoolTimeout

from core.errors import ServiceUnavailable

logger = logging.getLogger(__name__)

NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class Database:
    """url: postgresql+psycopg://user:password@host:5432/name"""

    def __init__(self, url: str, *, pool_size: int = 10, max_overflow: int = 20, pool_timeout: float = 5) -> None:
        self._engine = create_engine(
            url,
            pool_size=pool_size,
            max_overflow=max_overflow,
            pool_timeout=pool_timeout,
            pool_pre_ping=True,
            pool_recycle=1800,
            connect_args={"connect_timeout": 5},
        )

    def call(self, name: str, params: Mapping[str, Any] | None = None, *, timeout: int = 30) -> list[dict[str, Any]]:
        """Run a function ("public.register_loan") and return its rows. Each call is one transaction."""
        params = params or {}
        target = ".".join(_checked(part) for part in name.split("."))
        sql = f"SELECT * FROM {target}(" + ", ".join(f"{_checked(key)} => %s" for key in params) + ")"
        try:
            connection = self._engine.raw_connection()
        except (DBAPIError, psycopg.Error, PoolTimeout) as exc:
            raise _translated(name, exc) from exc
        try:
            cursor = connection.cursor()
            # "true": only for this transaction, so it does not stay in the connection
            cursor.execute("SELECT set_config('statement_timeout', %s, true)", (str(timeout * 1000),))
            cursor.execute(sql, tuple(params.values()))
            columns = [column[0] for column in cursor.description]
            rows = [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]
            cursor.close()
            connection.commit()
        except BaseException as exc:
            connection.invalidate()  # its state is unknown: do not give it to another request
            if isinstance(exc, psycopg.Error):
                raise _translated(name, exc) from exc
            raise
        finally:
            connection.close()
        return rows

    def close(self) -> None:
        self._engine.dispose()


def _translated(name: str, exc: Exception) -> Exception:
    original = getattr(exc, "orig", None) or exc
    # OperationalError: no connection, timeout or deadlock
    if isinstance(exc, PoolTimeout) or isinstance(original, psycopg.OperationalError):
        state = getattr(original, "sqlstate", None)
        logger.error("Database unavailable in %s: %s", name, state or type(original).__name__)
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
