"""Shared Sketcher helpers."""
from __future__ import annotations

import FreeCAD  # type: ignore
import Part  # type: ignore

from ..protocol import INVALID_PARAMS, NOT_FOUND, ProtocolError
from .helpers import placement_to_dict


def get_sketch(ctx, params):
    doc = ctx.active_document(params.get("document"))
    name = params.get("sketch")
    if not name:
        raise ProtocolError(INVALID_PARAMS, "sketch is required")
    sketch = ctx.get_object(doc, name)
    if sketch.TypeId != "Sketcher::SketchObject":
        raise ProtocolError(INVALID_PARAMS, f"Object is not a sketch: {name}", {"type": sketch.TypeId})
    return doc, sketch


def get_body(doc, name: str | None = None):
    if name:
        body = doc.getObject(name)
        if body is None or body.TypeId != "PartDesign::Body":
            raise ProtocolError(NOT_FOUND, f"PartDesign body not found: {name}")
        return body
    for obj in doc.Objects:
        if obj.TypeId == "PartDesign::Body":
            return obj
    body = doc.addObject("PartDesign::Body", "Body")
    doc.recompute()
    return body


def get_plane(body, name: str | None):
    key = (name or "XY").upper()
    if key not in ("XY", "XZ", "YZ"):
        raise ProtocolError(INVALID_PARAMS, "plane must be XY, XZ or YZ")
    target = key + "_Plane"
    for feature in body.Origin.OriginFeatures:
        if feature.Name == target:
            return feature
    raise ProtocolError(NOT_FOUND, f"Plane not found: {target}")


def point3(value, label: str = "point") -> FreeCAD.Vector:
    if not isinstance(value, (list, tuple)) or len(value) < 2:
        raise ProtocolError(INVALID_PARAMS, f"{label} must be [x, y] or [x, y, z]")
    z = float(value[2]) if len(value) > 2 else 0.0
    return FreeCAD.Vector(float(value[0]), float(value[1]), z)


def sketch_summary(sketch) -> dict:
    attachments = []
    for item in getattr(sketch, "AttachmentSupport", []) or []:
        try:
            attachments.append(item[0].Name)
        except Exception:
            attachments.append(str(item))
    return {
        "name": sketch.Name,
        "label": sketch.Label,
        "type": sketch.TypeId,
        "geometry_count": sketch.GeometryCount,
        "constraint_count": sketch.ConstraintCount,
        "placement": placement_to_dict(sketch.Placement),
        "attachment": attachments,
        "map_mode": str(getattr(sketch, "MapMode", "")),
    }


def solve(sketch) -> dict:
    try:
        code = sketch.solve()
        return {"solve_code": code, "fully_constrained": bool(getattr(sketch, "FullyConstrained", False))}
    except Exception as exc:
        return {"solve_error": str(exc), "fully_constrained": False}


def sketch_geometry_types(sketch) -> list[str]:
    types = []
    for index in range(sketch.GeometryCount):
        try:
            types.append(sketch.Geometry[index].__class__.__name__)
        except Exception:
            types.append("unknown")
    return types
