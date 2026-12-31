# Pydantic models for each route

Contents: [New routes](#new-routes) · [Existing routes](#existing-routes) · [Responses](#responses) · [Validation errors](#validation-errors) · [Checklist](#checklist)

## New routes

Define `Request` and `Response` in the file of the route. `Request` inherits from `StrictRequest` (`assets/core/models.py`), which rejects unknown fields and trims spaces.

```python
class Request(StrictRequest):
    project_id: int = Field(gt=0, description="Project", examples=[1])
    operation: Literal["loan", "return"] = Field(description="Loan or return")
    rfids: list[Epc] = Field(min_length=1, max_length=5000, description="RFID codes")
    notes: str | None = Field(default=None, max_length=500, description="Optional notes")
```

- **Required fields have no default.** Use `| None = None` only when the field may really be missing.
- **State the limits:** `gt`, `min_length`, `max_length`, `pattern`. Every text and list needs a maximum.
- **Describe every field:** the text appears in [Swagger](swagger.md).
- **Use `Literal` or `Enum`** for fixed options instead of unexplained numbers.
- **Use real types:** `datetime`, `Decimal`, `EmailStr`, and `list[...]` instead of text separated by commas. Join the list in `logic/`, when calling the procedure.
- **Use `SecretStr`** for passwords and keys, so they do not appear in logs.
- **Rules between fields** go in `@model_validator(mode="after")`. Rules that need the database go in `logic/`.
- **Numbers sent as text**, such as `"5"`, are accepted and converted; `"abc"` is rejected. Add `strict=True` to a field to reject both.

Types with rules, such as `Epc` or `Rut`, may be shared in `core/`, because they describe a value and not a route. Models may not.

## Existing routes

Many clients depend on behaviour that Pydantic would reject. Until each client is confirmed:

- Keep the project's compatible base model and its rules, for example an invalid number that becomes 0.
- Give each route its own model with only the fields it uses, copying types and defaults exactly.
- Do not add limits, required fields or `extra="forbid"`.

To make an existing route strict:

1. Log a warning with the **names** of the fields that are discarded, never their values.
2. Review the log for a period that covers normal use.
3. If no client depends on it, change the route. Otherwise publish the strict version under `/v2`.

Start with the routes that write: there, an invalid value turned into 0 can record wrong data.

## Responses

- **New routes** declare `response_model`. It documents the answer and prevents extra columns from being sent by accident.
- **Existing routes** keep their answers without `response_model`: it can remove fields, add empty ones or change formats, and some routes answer with different fields on success and on error.
- Do not return a database row directly. Build the response field by field, reading the columns by name.

## Validation errors

By default FastAPI returns HTTP 422 with the value received, which may be a password. Install `add_validation_errors` (`assets/core/models.py`) to return only the field and the reason:

```json
{"detail": [{"field": "body.project_id", "message": "Input should be greater than 0"}]}
```

If the project has an older error format, install this only where existing clients are not affected.

## Checklist

- [ ] The model belongs to one route and no other route imports it.
- [ ] It has only the fields that the route uses.
- [ ] Texts and lists have a maximum length.
- [ ] Passwords use `SecretStr`.
- [ ] There is a test with a missing field and one with an invalid value.
- [ ] In an existing route, types and defaults are the same as before.
