"""Registry of operation handlers exposed over the bridge."""
from __future__ import annotations

from typing import Any, Callable

Handler = Callable[[Any, dict[str, Any]], Any]
HANDLERS: dict[str, Handler] = {}


def method(name: str):
    """Register an operation handler under a dotted method name."""

    def decorator(fn: Handler) -> Handler:
        if name in HANDLERS:
            raise RuntimeError(f"Duplicate operation method: {name}")
        HANDLERS[name] = fn
        return fn

    return decorator
