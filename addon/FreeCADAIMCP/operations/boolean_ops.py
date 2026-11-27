"""Part boolean operations (cut / fuse / common)."""
from __future__ import annotations

from ..protocol import INVALID_PARAMS, OPERATION_FAILED, ProtocolError
from .helpers import mutating, object_summary
from .registry import method


@method("boolean.operate")
@mutating()
def operate(ctx, params):
    doc = ctx.active_document(params.get("document"))
    operation = str(params.get("operation", "cut")).lower()

    if operation == "fuse" and params.get("objects"):
        names = params["objects"]
        if not isinstance(names, list) or len(names) < 2:
            raise ProtocolError(INVALID_PARAMS, "objects must contain at least two object names")
        objects = [ctx.get_object(doc, name) for name in names]
        feature = doc.addObject("Part::MultiFuse", params.get("name") or "Fuse")
        feature.Shapes = objects
    elif operation in ("cut", "fuse", "common"):
        if not params.get("base") or not params.get("tool"):
            raise ProtocolError(INVALID_PARAMS, f"{operation} requires base and tool objects")
        base = ctx.get_object(doc, params["base"])
        tool = ctx.get_object(doc, params["tool"])
        class_name = {"cut": "Part::Cut", "fuse": "Part::Fuse", "common": "Part::Common"}[operation]
        feature = doc.addObject(class_name, params.get("name") or operation.title())
        feature.Base = base
        feature.Tool = tool
    else:
        raise ProtocolError(INVALID_PARAMS, f"Unknown boolean operation: {operation}")

    if params.get("label"):
        feature.Label = str(params["label"])
    if hasattr(feature, "Refine"):
        feature.Refine = bool(params.get("refine", True))
    doc.recompute()
    shape = getattr(feature, "Shape", None)
    if shape is None or shape.isNull():
        raise ProtocolError(OPERATION_FAILED, f"Boolean {operation} did not produce a valid shape")
    return {"operation": operation, "feature": object_summary(feature, include_shape=True)}
