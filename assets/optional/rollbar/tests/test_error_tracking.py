import json

import pytest
import rollbar
from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.errors import NotFound, add_app_errors
from services.error_tracking import ErrorTracker


@pytest.fixture
def sent(monkeypatch):
    payloads = []
    monkeypatch.setattr(rollbar, "_initialized", False)
    monkeypatch.setattr(rollbar, "send_payload", lambda payload, token: payloads.append(payload))
    return payloads


@pytest.fixture
def http(sent):
    app = FastAPI()
    add_app_errors(app, report=ErrorTracker("test-token", "test", "1").report)

    @app.get("/broken")
    def broken():
        password = "do-not-send"
        raise RuntimeError("failed" if password else "")

    @app.get("/missing")
    def missing():
        raise NotFound("Not found")

    return TestClient(app, raise_server_exceptions=False)


def test_unexpected_errors_are_sent_without_local_variables(http, sent):
    answer = http.get("/broken")
    assert (answer.status_code, answer.json()) == (500, {"detail": "Internal server error"})
    assert len(sent) == 1
    text = json.dumps(sent[0], default=str)
    assert "RuntimeError" in text
    assert '"locals"' not in text


def test_expected_errors_are_not_sent(http, sent):
    assert http.get("/missing").status_code == 404
    assert sent == []


def test_a_failure_of_rollbar_does_not_change_the_answer(http, monkeypatch):
    def fail(*args):
        raise OSError("no network")

    monkeypatch.setattr(rollbar, "report_exc_info", fail)
    assert http.get("/broken").status_code == 500
