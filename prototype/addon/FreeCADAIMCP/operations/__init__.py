"""Operation modules.  Importing this package registers every handler."""
from __future__ import annotations

from .registry import HANDLERS

# Import order does not matter; each module registers itself with @method().
from . import (  # noqa: E402,F401
    boolean_ops,
    document,
    export_ops,
    object_ops,
    partdesign,
    primitives,
    scene,
    sketch,
    sketch_constraints,
    sketch_inspect,
    system,
    transaction_ops,
    transform_ops,
    view_ops,
)


def get_handlers() -> dict:
    return dict(HANDLERS)
