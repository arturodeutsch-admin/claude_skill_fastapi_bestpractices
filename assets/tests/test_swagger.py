"""Every route is documented. Needs the application in main.py, as "app"."""

import json

import pytest

from main import app

# Public routes that answer 401 to a wrong password. Adjust it to the project.
LOGINS = {"/auth/login"}

SPEC = app.openapi()
SCHEMAS = SPEC.get("components", {}).get("schemas", {})
OPERATIONS = [
    pytest.param(path, operation, id=f"{method.upper()} {path}")
    for path, methods in SPEC["paths"].items()
    for method, operation in methods.items()
]


def fields_without_description(schema: dict) -> list[str]:
    name = schema.get("$ref", "").rsplit("/", 1)[-1]
    properties = SCHEMAS.get(name, schema).get("properties", {})
    return [field for field, content in properties.items() if not content.get("description")]


def has_own_summary(operation: dict) -> bool:
    """Without a summary, FastAPI writes one from the name of the function: register_loan, "Register Loan"."""
    summary = operation.get("summary", "")
    automatic = summary == summary.title() and operation["operationId"].startswith(summary.lower().replace(" ", "_"))
    return bool(summary) and not automatic


def has_response_model(operation: dict) -> bool:
    """JSON answers must use a model. A plain dict or list says nothing about the fields."""
    answers = [answer.get("content", {}) for code, answer in operation["responses"].items() if code.startswith("2")]
    schemas = [content["application/json"] for content in answers if "application/json" in content]
    return all("$ref" in json.dumps(schema) for schema in schemas)


@pytest.mark.parametrize(("path", "operation"), OPERATIONS)
def test_route_is_documented(path, operation):
    assert has_own_summary(operation), "summary is missing"
    assert operation.get("tags"), "it has no group"
    assert has_response_model(operation), "response_model is missing"
    for content in operation.get("requestBody", {}).get("content", {}).values():
        assert fields_without_description(content["schema"]) == [], "fields without description"


@pytest.mark.parametrize(("path", "operation"), OPERATIONS)
def test_protected_routes_have_the_authorize_button(path, operation):
    if path in LOGINS:
        assert not operation.get("security")
        return
    assert ("401" in operation["responses"]) == bool(operation.get("security"))
