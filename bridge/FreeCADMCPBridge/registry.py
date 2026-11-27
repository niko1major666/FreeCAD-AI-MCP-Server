"""Operation registry and shared context."""
from __future__ import annotations

from typing import Any, Callable

HANDLERS: dict[str, Callable[[Any, dict[str, Any]], Any]] = {}


def method(name: str):
    def decorator(fn):
        if name in HANDLERS:
            raise RuntimeError(f"Duplicate bridge method: {name}")
        HANDLERS[name] = fn
        return fn

    return decorator


class OperationContext:
    def __init__(self, backend: str, queue_depth: Callable[[], int]):
        self.backend = backend
        self.queue_depth = queue_depth
