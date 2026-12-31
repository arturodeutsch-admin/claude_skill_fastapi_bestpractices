# Swagger

FastAPI creates the page from the code, so the documentation of a route lives in the file of that route. Do not write a separate document: it would soon be out of date.

- `/docs`: Swagger, to read and try the API.
- `/redoc`: the same content, only to read.
- `/openapi.json`: the document that other tools import, such as Postman.

It is part of the base of every new project, not an optional feature.

## In each route

```python
class Request(StrictRequest):
    project_id: int = Field(gt=0, description="Project", examples=[1])


@router.post(
    "/register",
    response_model=Response,
    summary="Records a loan or a return",
    responses=error_responses(403, 409, 503),
)
def register_loan(...) -> dict:
    """Longer explanation, only if the summary is not enough. It appears in Swagger."""
```

- **`summary`**: what the route does, in a few words.
- **`response_model`**: what it returns.
- **`description` in every field** of the request, and an example when the format is not obvious.
- **`responses`**: the errors that this route can give, with `error_responses` of `assets/core/docs.py`. The loader adds 401, 422 and 500.
- The area gives the group. Do not write `tags`.

Examples use invented data. Never copy a real tag, person, e-mail, token or address. The docstring is public too: leave out tables, servers and pending work.

## The Authorize button

It appears when `require_user` reads the token with `HTTPBearer`, and not with a plain `Header`:

```python
bearer = HTTPBearer(auto_error=False)


def require_user(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> User:
    if credentials is None:
        raise HTTPException(401, "Missing or invalid token", headers={"WWW-Authenticate": "Bearer"})
    ...
```

To use it: call the login route, copy the token, press **Authorize** and paste it without the word `Bearer`.

## In main.py

```python
app = FastAPI(title="Loans API", version="1.0.0", description="...", **docs_urls(settings.docs_enabled))
```

- `docs_enabled` is `False` by default, and `True` in development. In production the page would show every route to anyone. If clients need it there, publish it only on the internal network.
- Closing the documentation does not protect the routes. The token does.
- **Try it out** runs the real operation: with a production address, it records real data.
- The page loads its files from the internet. On a network without access it stays blank: serve those files from the project, as the FastAPI documentation explains.

## Test

`assets/tests/test_swagger.py` fails if a route has no summary, group or response model, if a request field has no description, or if a protected route does not show the Authorize button.

## Existing projects

Keep the documentation it already has. Add `summary`, descriptions and errors without changing `response_model`: adding one to an existing route can change its answer. If the project has its own wrapper, add them through it, and do not copy the test until the routes are complete.
