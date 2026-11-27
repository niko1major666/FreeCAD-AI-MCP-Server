"""Part workbench primitive creation."""
from __future__ import annotations

import FreeCAD  # type: ignore

from ..protocol import INVALID_PARAMS, OPERATION_FAILED, ProtocolError
from .helpers import apply_placement, mutating, object_summary
from .registry import method

PRIMITIVES = {
    "box": "Part::Box",
    "cylinder": "Part::Cylinder",
    "sphere": "Part::Sphere",
    "cone": "Part::Cone",
    "torus": "Part::Torus",
    "wedge": "Part::Wedge",
}

DEFAULT_NAMES = {
    "box": "Box",
    "cylinder": "Cylinder",
    "sphere": "Sphere",
    "cone": "Cone",
    "torus": "Torus",
    "wedge": "Wedge",
}


def _positive(params, key, default):
    value = params.get(key, default)
    try:
        value = float(value)
    except (TypeError, ValueError) as exc:
        raise ProtocolError(INVALID_PARAMS, f"{key} must be a number") from exc
    if value <= 0:
        raise ProtocolError(INVALID_PARAMS, f"{key} must be greater than zero")
    return value


@method("primitive.create")
@mutating()
def create(ctx, params):
    doc = ctx.active_document(params.get("document"))
    kind = str(params.get("kind", "box")).lower()
    if kind not in PRIMITIVES:
        raise ProtocolError(INVALID_PARAMS, f"Unknown primitive kind: {kind}", {"allowed": sorted(PRIMITIVES)})

    obj = doc.addObject(PRIMITIVES[kind], params.get("name") or DEFAULT_NAMES[kind])
    if params.get("label"):
        obj.Label = str(params["label"])

    if kind == "box":
        obj.Length = _positive(params, "length", 10.0)
        obj.Width = _positive(params, "width", 10.0)
        obj.Height = _positive(params, "height", 10.0)
    elif kind == "cylinder":
        obj.Radius = _positive(params, "radius", 5.0)
        obj.Height = _positive(params, "height", 10.0)
        obj.Angle = float(params.get("angle", 360.0))
    elif kind == "sphere":
        obj.Radius = _positive(params, "radius", 5.0)
        obj.Angle1 = float(params.get("angle1", -90.0))
        obj.Angle2 = float(params.get("angle2", 90.0))
        obj.Angle3 = float(params.get("angle", 360.0))
    elif kind == "cone":
        obj.Radius1 = _positive(params, "radius", 5.0)
        obj.Radius2 = float(params.get("radius2", 2.0))
        obj.Height = _positive(params, "height", 10.0)
        obj.Angle = float(params.get("angle", 360.0))
    elif kind == "torus":
        obj.Radius1 = _positive(params, "radius", 10.0)
        obj.Radius2 = _positive(params, "radius2", 2.0)
        obj.Angle1 = float(params.get("angle1", -180.0))
        obj.Angle2 = float(params.get("angle2", 180.0))
        obj.Angle3 = float(params.get("angle", 360.0))
    elif kind == "wedge":
        obj.Xmin = float(params.get("xmin", 0.0))
        obj.Ymin = float(params.get("ymin", 0.0))
        obj.Zmin = float(params.get("zmin", 0.0))
        obj.Xmax = _positive(params, "length", 10.0)
        obj.Ymax = _positive(params, "width", 10.0)
        obj.Zmax = _positive(params, "height", 10.0)

    apply_placement(obj, params.get("placement"))
    doc.recompute()
    if not getattr(obj, "Shape", None) or obj.Shape.isNull():
        raise ProtocolError(OPERATION_FAILED, f"FreeCAD did not produce a shape for {kind}")
    return object_summary(obj, include_shape=True)
