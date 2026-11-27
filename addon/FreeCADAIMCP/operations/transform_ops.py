"""Placement and transform operations."""
from __future__ import annotations

import FreeCAD  # type: ignore

from ..protocol import INVALID_PARAMS, ProtocolError
from .helpers import apply_placement, mutating, placement_to_dict, vector
from .registry import method


@method("transform.move")
@mutating()
def move(ctx, params):
    doc = ctx.active_document(params.get("document"))
    obj = ctx.get_object(doc, params["object"])
    delta = FreeCAD.Vector(*vector(params.get("vector"), (0.0, 0.0, 0.0)))
    placement = obj.Placement
    if bool(params.get("relative", True)):
        placement.Base = placement.Base + delta
    else:
        placement.Base = delta
    obj.Placement = placement
    doc.recompute()
    return {"object": obj.Name, "placement": placement_to_dict(obj.Placement)}


@method("transform.rotate")
@mutating()
def rotate(ctx, params):
    doc = ctx.active_document(params.get("document"))
    obj = ctx.get_object(doc, params["object"])
    axis = FreeCAD.Vector(*vector(params.get("axis"), (0.0, 0.0, 1.0)))
    angle = float(params.get("angle_deg", 0.0))
    rotation = FreeCAD.Rotation(axis, angle)
    if bool(params.get("relative", True)):
        obj.Placement.Rotation = rotation * obj.Placement.Rotation
    else:
        obj.Placement.Rotation = rotation
    if params.get("center"):
        center = FreeCAD.Vector(*vector(params["center"]))
        obj.Placement.Base = center + rotation.multVec(obj.Placement.Base - center)
    doc.recompute()
    return {"object": obj.Name, "placement": placement_to_dict(obj.Placement)}


@method("transform.set_placement")
@mutating()
def set_placement(ctx, params):
    doc = ctx.active_document(params.get("document"))
    obj = ctx.get_object(doc, params["object"])
    spec = params.get("placement")
    if not isinstance(spec, dict):
        raise ProtocolError(INVALID_PARAMS, "placement must be an object with position and optional rotation")
    apply_placement(obj, spec)
    doc.recompute()
    return {"object": obj.Name, "placement": placement_to_dict(obj.Placement)}


@method("transform.info")
def info(ctx, params):
    doc = ctx.active_document(params.get("document"))
    obj = ctx.get_object(doc, params["object"])
    return {"object": obj.Name, "placement": placement_to_dict(obj.Placement)}
