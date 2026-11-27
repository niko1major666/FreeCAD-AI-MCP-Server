"""PartDesign body and feature operations."""
from __future__ import annotations

import FreeCAD  # type: ignore

from ..protocol import INVALID_PARAMS, NOT_FOUND, OPERATION_FAILED, ProtocolError
from .helpers import mutating, object_summary
from .registry import method


def _body_for_feature(doc, feature, body_name: str | None = None):
    if body_name:
        body = doc.getObject(body_name)
        if body is None or body.TypeId != "PartDesign::Body":
            raise ProtocolError(NOT_FOUND, f"PartDesign body not found: {body_name}")
        return body
    for obj in doc.Objects:
        if obj.TypeId == "PartDesign::Body" and feature in obj.Group:
            return obj
    raise ProtocolError(NOT_FOUND, f"Object is not inside a PartDesign body: {feature.Name}")


def _edges(values) -> list[str]:
    if not isinstance(values, list) or not values:
        raise ProtocolError(INVALID_PARAMS, "edges must be a non-empty list of edge numbers or names")
    result = []
    for item in values:
        if isinstance(item, bool):
            raise ProtocolError(INVALID_PARAMS, "edges must contain integers or strings")
        if isinstance(item, int):
            result.append(f"Edge{item}")
        elif isinstance(item, str) and item.isdigit():
            result.append(f"Edge{item}")
        elif isinstance(item, str):
            result.append(item)
        else:
            raise ProtocolError(INVALID_PARAMS, "edges must contain integers or strings")
    return result


def _check_feature(feature, label: str) -> None:
    shape = getattr(feature, "Shape", None)
    if shape is None or shape.isNull():
        state = [str(item) for item in getattr(feature, "State", [])]
        raise ProtocolError(OPERATION_FAILED, f"{label} did not produce a valid shape", {"state": state})


@method("body.create")
@mutating()
def body_create(ctx, params):
    doc = ctx.active_document(params.get("document"))
    body = doc.addObject("PartDesign::Body", params.get("name") or "Body")
    if params.get("label"):
        body.Label = str(params["label"])
    doc.recompute()
    return {"body": object_summary(body), "features": [obj.Name for obj in body.Group]}


@method("partdesign.pad")
@mutating()
def pad(ctx, params):
    doc = ctx.active_document(params.get("document"))
    sketch = ctx.get_object(doc, params["sketch"])
    body = _body_for_feature(doc, sketch, params.get("body"))
    feature = body.newObject("PartDesign::Pad", params.get("name") or "Pad")
    feature.Profile = sketch
    feature.Length = float(params.get("length", 10.0))
    if feature.Length <= 0:
        raise ProtocolError(INVALID_PARAMS, "length must be greater than zero")
    if hasattr(feature, "Symmetric"):
        feature.Symmetric = bool(params.get("symmetric", False))
    elif bool(params.get("symmetric", False)) and hasattr(feature, "Midplane"):
        feature.Midplane = True
    if hasattr(feature, "Reversed"):
        feature.Reversed = bool(params.get("reversed", False))
    if params.get("midplane") and hasattr(feature, "Midplane"):
        feature.Midplane = True
    doc.recompute()
    _check_feature(feature, "Pad")
    return {"body": body.Name, "feature": object_summary(feature, include_shape=True)}


@method("partdesign.pocket")
@mutating()
def pocket(ctx, params):
    doc = ctx.active_document(params.get("document"))
    sketch = ctx.get_object(doc, params["sketch"])
    body = _body_for_feature(doc, sketch, params.get("body"))
    feature = body.newObject("PartDesign::Pocket", params.get("name") or "Pocket")
    feature.Profile = sketch
    feature.Length = float(params.get("length", 10.0))
    if feature.Length <= 0:
        raise ProtocolError(INVALID_PARAMS, "length must be greater than zero")
    if hasattr(feature, "Symmetric"):
        feature.Symmetric = bool(params.get("symmetric", False))
    elif bool(params.get("symmetric", False)) and hasattr(feature, "Midplane"):
        feature.Midplane = True
    if hasattr(feature, "Reversed"):
        feature.Reversed = bool(params.get("reversed", False))
    if params.get("midplane") and hasattr(feature, "Midplane"):
        feature.Midplane = True
    doc.recompute()
    _check_feature(feature, "Pocket")
    return {"body": body.Name, "feature": object_summary(feature, include_shape=True)}


@method("partdesign.fillet")
@mutating()
def fillet(ctx, params):
    doc = ctx.active_document(params.get("document"))
    base = ctx.get_object(doc, params["base"])
    body = _body_for_feature(doc, base, params.get("body"))
    feature = body.newObject("PartDesign::Fillet", params.get("name") or "Fillet")
    feature.Base = (base, _edges(params.get("edges")))
    feature.Radius = float(params.get("radius", 1.0))
    if feature.Radius <= 0:
        raise ProtocolError(INVALID_PARAMS, "radius must be greater than zero")
    doc.recompute()
    _check_feature(feature, "Fillet")
    return {"body": body.Name, "feature": object_summary(feature, include_shape=True)}


@method("partdesign.chamfer")
@mutating()
def chamfer(ctx, params):
    doc = ctx.active_document(params.get("document"))
    base = ctx.get_object(doc, params["base"])
    body = _body_for_feature(doc, base, params.get("body"))
    feature = body.newObject("PartDesign::Chamfer", params.get("name") or "Chamfer")
    feature.Base = (base, _edges(params.get("edges")))
    feature.Size = float(params.get("size", 1.0))
    if feature.Size <= 0:
        raise ProtocolError(INVALID_PARAMS, "size must be greater than zero")
    doc.recompute()
    _check_feature(feature, "Chamfer")
    return {"body": body.Name, "feature": object_summary(feature, include_shape=True)}
