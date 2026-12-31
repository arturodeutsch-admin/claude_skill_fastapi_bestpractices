"""Needs a database for tests only, in TEST_DATABASE_URL. It creates and deletes objects named skill_*."""

import os
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from psycopg import Error as DriverError
from sqlalchemy import create_engine, text

from core.errors import ServiceUnavailable
from database.client import Database

URL = os.getenv("TEST_DATABASE_URL")
DEAD_URL = "postgresql+psycopg://user:hidden@127.0.0.1:1/x"
SCHEMA = "public"
needs_database = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")

DROP = """
DROP FUNCTION IF EXISTS public.skill_echo, public.skill_empty, public.skill_count, public.skill_insert,
    public.skill_slow, public.skill_timeout;
DROP TABLE IF EXISTS public.skill_items;
"""
CREATE = """
CREATE TABLE public.skill_items (id INT GENERATED ALWAYS AS IDENTITY);
CREATE FUNCTION public.skill_echo(INOUT number INT, INOUT text TEXT) RETURNS SETOF RECORD
    LANGUAGE sql AS $$ SELECT $1, $2 $$;
CREATE FUNCTION public.skill_empty() RETURNS TABLE (id INT) LANGUAGE sql AS $$ SELECT 1 WHERE false $$;
CREATE FUNCTION public.skill_count() RETURNS TABLE (total BIGINT)
    LANGUAGE sql AS $$ SELECT count(*) FROM public.skill_items $$;
CREATE FUNCTION public.skill_insert(fail INT) RETURNS TABLE (code INT) LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO public.skill_items DEFAULT VALUES;
    IF fail = 1 THEN RAISE EXCEPTION 'failed'; END IF;
    RETURN QUERY SELECT 1;
END $$;
CREATE FUNCTION public.skill_slow() RETURNS TABLE (code INT) LANGUAGE sql AS $$ SELECT 1 FROM pg_sleep(3) $$;
CREATE FUNCTION public.skill_timeout() RETURNS TABLE (value TEXT)
    LANGUAGE sql AS $$ SELECT current_setting('statement_timeout') $$;
"""


@pytest.fixture(scope="module")
def db():
    admin = create_engine(URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(DROP))
        connection.execute(text(CREATE))
    database = Database(URL)
    yield database
    database.close()
    with admin.connect() as connection:
        connection.execute(text(DROP))
    admin.dispose()


@needs_database
def test_each_call_has_its_own_timeout(db):
    assert db.call("public.skill_timeout", timeout=7) == [{"value": "7s"}]
    assert db.call("public.skill_timeout", timeout=9) == [{"value": "9s"}]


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
