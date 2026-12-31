"""Needs a database for tests only, in TEST_DATABASE_URL. It creates and deletes objects named skill_*."""

import os
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from pyodbc import Error as DriverError
from sqlalchemy import create_engine, text

from core.errors import ServiceUnavailable
from database.client import Database

URL = os.getenv("TEST_DATABASE_URL")
DEAD_URL = "mssql+pyodbc://user:hidden@127.0.0.1:1/x?driver=ODBC+Driver+18+for+SQL+Server"
SCHEMA = "dbo"
needs_database = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")

DROP = """
DROP PROCEDURE IF EXISTS dbo.skill_echo, dbo.skill_empty, dbo.skill_count, dbo.skill_insert, dbo.skill_slow,
    dbo.skill_noisy, dbo.skill_late_error, dbo.skill_rejected;
DROP TABLE IF EXISTS dbo.skill_items;
"""
CREATE = [
    "CREATE TABLE dbo.skill_items (id INT IDENTITY)",
    "CREATE PROCEDURE dbo.skill_echo @number INT, @text NVARCHAR(100) AS SELECT @number AS number, @text AS text",
    "CREATE PROCEDURE dbo.skill_empty AS SELECT 1 AS id WHERE 1 = 0",
    "CREATE PROCEDURE dbo.skill_count AS SELECT COUNT(*) AS total FROM dbo.skill_items",
    """CREATE PROCEDURE dbo.skill_insert @fail INT AS
       SET XACT_ABORT ON; BEGIN TRAN;
       INSERT INTO dbo.skill_items DEFAULT VALUES;
       IF @fail = 1 THROW 50000, 'failed', 1;
       COMMIT""",
    "CREATE PROCEDURE dbo.skill_slow AS WAITFOR DELAY '00:00:03'",
    """CREATE PROCEDURE dbo.skill_noisy AS
       PRINT 'message'; INSERT INTO dbo.skill_items DEFAULT VALUES; SELECT 1 AS first; SELECT 2 AS second""",
    "CREATE PROCEDURE dbo.skill_late_error AS SELECT 1 AS id; THROW 50000, 'late', 1",
    """CREATE PROCEDURE dbo.skill_rejected AS
       BEGIN TRY BEGIN TRAN; INSERT INTO dbo.skill_items DEFAULT VALUES; THROW 50000, 'x', 1; END TRY
       BEGIN CATCH ROLLBACK; SELECT -1 AS code, 'Already on loan' AS message; END CATCH""",
]


@pytest.fixture(scope="module")
def db():
    admin = create_engine(URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        for statement in [DROP, *CREATE]:
            connection.execute(text(statement))
    database = Database(URL)
    yield database
    database.close()
    with admin.connect() as connection:
        connection.execute(text(DROP))
    admin.dispose()


@needs_database
def test_skips_messages_and_returns_the_first_result(db):
    assert db.call("dbo.skill_noisy") == [{"first": 1}]


@needs_database
def test_an_error_after_the_first_result_is_not_hidden(db):
    with pytest.raises(DriverError):
        db.call("dbo.skill_late_error")


@needs_database
def test_a_procedure_may_undo_its_transaction_and_return_a_code(db):
    before = db.call("dbo.skill_count")[0]["total"]
    assert db.call("dbo.skill_rejected") == [{"code": -1, "message": "Already on loan"}]
    assert db.call("dbo.skill_count")[0]["total"] == before


@needs_database
def test_returns_rows_and_sends_values_as_parameters(db):
    text = "it's; DROP TABLE x -- ñ"
    assert db.call(f"{SCHEMA}.skill_echo", {"number": 7, "text": text}) == [{"number": 7, "text": text}]
    assert db.call(f"{SCHEMA}.skill_echo", {"number": None, "text": None}) == [{"number": None, "text": None}]


@needs_database
def test_no_rows_is_an_empty_list(db):
    assert db.call(f"{SCHEMA}.skill_empty") == []


@needs_database
def test_changes_are_saved(db):
    before = db.call(f"{SCHEMA}.skill_count")[0]["total"]
    db.call(f"{SCHEMA}.skill_insert", {"fail": 0})
    assert db.call(f"{SCHEMA}.skill_count")[0]["total"] == before + 1


@needs_database
def test_an_error_undoes_the_changes_and_is_not_hidden(db):
    before = db.call(f"{SCHEMA}.skill_count")[0]["total"]
    with pytest.raises(DriverError):
        db.call(f"{SCHEMA}.skill_insert", {"fail": 1})
    assert db.call(f"{SCHEMA}.skill_count")[0]["total"] == before


@needs_database
def test_a_slow_call_stops_and_the_next_one_works(db):
    start = time.monotonic()
    with pytest.raises(ServiceUnavailable):
        db.call(f"{SCHEMA}.skill_slow", timeout=1)
    assert time.monotonic() - start < 4
    assert db.call(f"{SCHEMA}.skill_echo", {"number": 1, "text": "a"})[0]["number"] == 1


@needs_database
def test_simultaneous_calls_do_not_mix(db):
    with ThreadPoolExecutor(20) as pool:
        rows = pool.map(lambda n: db.call(f"{SCHEMA}.skill_echo", {"number": n, "text": str(n)}), range(200))
        assert [row[0]["number"] for row in rows] == list(range(200))


@needs_database
def test_when_all_connections_are_busy_it_answers_soon():
    small = Database(URL, pool_size=1, max_overflow=0, pool_timeout=0.3)
    with ThreadPoolExecutor(1) as pool:
        slow = pool.submit(small.call, f"{SCHEMA}.skill_slow")
        time.sleep(1)
        with pytest.raises(ServiceUnavailable):
            small.call(f"{SCHEMA}.skill_empty")
        slow.result()
    small.close()


def test_without_a_server_it_is_unavailable():
    dead = Database(DEAD_URL)
    with pytest.raises(ServiceUnavailable) as error:
        dead.call(f"{SCHEMA}.skill_empty")
    assert "hidden" not in str(error.value)


@pytest.mark.parametrize("name", ["a; DROP TABLE x", "a b", "", "a..b", "a]"])
def test_refuses_names_that_are_not_identifiers(name):
    offline = Database(DEAD_URL)
    with pytest.raises(ValueError):
        offline.call(name)
    with pytest.raises(ValueError):
        offline.call("a", {name: 1})
