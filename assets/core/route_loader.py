"""Loads the routes of an area: one file, one route."""

import pkgutil
from collections.abc import Callable
from importlib import import_module
from types import ModuleType
from typing import Any

from fastapi import APIRouter, Depends

from core.docs import error_responses


def load_area(package: ModuleType, prefix: str, require_user: Callable[..., Any]) -> APIRouter:
    """Router with every route of the folder. Any problem stops the application at startup.

    Files that start with "_" are not routes. A route requires a token unless its file has PUBLIC = True.
    """
    area = APIRouter(prefix=prefix, tags=[prefix.strip("/")])
    seen: dict[tuple[str, str], str] = {}
    for info in pkgutil.iter_modules(package.__path__):
        if info.name.startswith("_"):
            continue
        module = import_module(f"{package.__name__}.{info.name}")
        router = getattr(module, "router", None)
        if not isinstance(router, APIRouter) or len(router.routes) != 1:
            raise RuntimeError(f"{module.__name__} must have a 'router' with exactly one route")
        [route] = router.routes
        for method in route.methods:
            key = (method, route.path.lower())
            if key in seen:
                raise RuntimeError(f"{method} {prefix}{route.path} is in both {seen[key]}.py and {info.name}.py")
            seen[key] = info.name
        public = getattr(module, "PUBLIC", False) is True
        area.include_router(
            router,
            dependencies=[] if public else [Depends(require_user)],
            responses=error_responses(422, 500) if public else error_responses(401, 422, 500),
        )
    return area
