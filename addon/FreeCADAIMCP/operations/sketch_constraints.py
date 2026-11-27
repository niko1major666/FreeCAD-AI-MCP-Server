"""Sketcher constraint operations."""
from __future__ import annotations

import math

import Sketcher  # type: ignore

from ..protocol import INVALID_PARAMS, OPERATION_FAILED, ProtocolError
from .helpers import mutating
from .registry import method
from .sketch_common import get_sketch, sketch_summary, solve


def _geom(spec: dict, key: str = "geometry") -> int:
    try:
        return int(spec[key])
    except (KeyError, TypeError, ValueError) as exc:
        raise ProtocolError(INVALID_PARAMS, f"{key} is required and must be an integer") from exc


def _val(spec: dict) -> float:
    try:
        return float(spec["value"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ProtocolError(INVALID_PARAMS, "value is required and must be a number") from exc


def _make_constraint(spec: dict):
    kind = str(spec.get("type", "")).lower()
    g1 = spec.get("geometry1", spec.get("geometry"))
    if g1 is None:
        raise ProtocolError(INVALID_PARAMS, "geometry1 (or geometry) is required")

    if kind == "coincident":
        return Sketcher.Constraint("Coincident", int(g1), int(spec.get("point1", 1)), int(spec["geometry2"]), int(spec.get("point2", 1)))
    if kind == "horizontal":
        return Sketcher.Constraint("Horizontal", int(g1))
    if kind == "vertical":
        return Sketcher.Constraint("Vertical", int(g1))
    if kind == "equal":
        return Sketcher.Constraint("Equal", int(g1), int(spec["geometry2"]))
    if kind == "parallel":
        return Sketcher.Constraint("Parallel", int(g1), int(spec["geometry2"]))
    if kind == "perpendicular":
        return Sketcher.Constraint("Perpendicular", int(g1), int(spec["geometry2"]))
    if kind == "tangent":
        return Sketcher.Constraint("Tangent", int(g1), int(spec["geometry2"]))
    if kind == "block":
        return Sketcher.Constraint("Block", int(g1))
    if kind == "radius":
        return Sketcher.Constraint("Radius", int(g1), _val(spec))
    if kind == "diameter":
        return Sketcher.Constraint("Diameter", int(g1), _val(spec))

    if kind == "distance":
        if "geometry2" in spec:
            return Sketcher.Constraint("Distance", int(g1), int(spec.get("point1", 1)), int(spec["geometry2"]), int(spec.get("point2", 1)), _val(spec))
        return Sketcher.Constraint("Distance", int(g1), _val(spec))

    if kind in ("distance_x", "distance_y"):
        name = "DistanceX" if kind == "distance_x" else "DistanceY"
        if "geometry2" in spec:
            return Sketcher.Constraint(name, int(g1), int(spec.get("point1", 1)), int(spec["geometry2"]), int(spec.get("point2", 1)), _val(spec))
        return Sketcher.Constraint(name, int(g1), int(spec.get("point1", 1)), _val(spec))

    if kind == "angle":
        angle = float(spec.get("angle_deg", spec.get("value", 0.0)))
        if "geometry2" in spec:
            return Sketcher.Constraint("Angle", int(g1), int(spec["geometry2"]), math.radians(angle))
        return Sketcher.Constraint("Angle", int(g1), math.radians(angle))

    raise ProtocolError(INVALID_PARAMS, f"Unknown constraint type: {kind}")


@method("sketch.add_constraint")
@mutating()
def add_constraint(ctx, params):
    doc, sketch = get_sketch(ctx, params)
    specs = params.get("constraints")
    if not isinstance(specs, list) or not specs:
        raise ProtocolError(INVALID_PARAMS, "constraints must be a non-empty list")
    added = []
    for index, spec in enumerate(specs):
        if not isinstance(spec, dict):
            raise ProtocolError(INVALID_PARAMS, f"constraints[{index}] must be an object")
        try:
            cid = sketch.addConstraint(_make_constraint(spec))
            added.append({"index": cid, "type": str(spec.get("type", "")).lower()})
        except ProtocolError:
            raise
        except Exception as exc:
            raise ProtocolError(
                OPERATION_FAILED,
                f"Constraint {index} failed: {exc}",
                {"index": index, "spec": spec},
            ) from exc
    doc.recompute()
    return {"sketch": sketch.Name, "added": added, "summary": sketch_summary(sketch), "solve": solve(sketch)}
