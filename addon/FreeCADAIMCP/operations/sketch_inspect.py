"""Read-only sketch inspection operations."""
from __future__ import annotations

from .registry import method
from .sketch_common import get_sketch, sketch_geometry_types, sketch_summary, solve


@method("sketch.summary")
def summary(ctx, params):
    doc, sketch = get_sketch(ctx, params)
    return {
        "sketch": sketch_summary(sketch),
        "solve": solve(sketch),
        "geometry_types": sketch_geometry_types(sketch),
    }


@method("sketch.validate")
def validate(ctx, params):
    doc, sketch = get_sketch(ctx, params)
    return {
        "sketch": sketch_summary(sketch),
        "solve": solve(sketch),
        "geometry_types": sketch_geometry_types(sketch),
        "fully_constrained": bool(getattr(sketch, "FullyConstrained", False)),
    }
