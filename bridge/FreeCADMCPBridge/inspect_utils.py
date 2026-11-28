"""Shared read-only helpers for object, shape and tree summaries."""
from __future__ import annotations

import math
from typing import Any

import FreeCAD  # type: ignore

_PARAMETER_TYPES = {
    "App::PropertyBool",
    "App::PropertyInteger",
    "App::PropertyFloat",
    "App::PropertyString",
    "App::PropertyLength",
    "App::PropertyDistance",
    "App::PropertyAngle",
    "App::PropertyPercent",
    "App::PropertyQuantity",
    "App::PropertyEnumeration",
}


def shape_summary(shape) -> dict[str, Any]:
    if shape is None:
        return {"valid": False, "reason": "no_shape"}
    try:
        if shape.isNull():
            return {"valid": False, "reason": "null_shape"}
        bbox = shape.BoundBox
        return {
            "valid": bool(shape.isValid()),
            "solids": len(shape.Solids),
            "shells": len(shape.Shells),
            "faces": len(shape.Faces),
            "edges": len(shape.Edges),
            "vertices": len(shape.Vertexes),
            "volume": round(float(shape.Volume), 6),
            "area": round(float(shape.Area), 6),
            "bbox": {
                "x": [round(bbox.XMin, 6), round(bbox.XMax, 6)],
                "y": [round(bbox.YMin, 6), round(bbox.YMax, 6)],
                "z": [round(bbox.ZMin, 6), round(bbox.ZMax, 6)],
            },
        }
    except Exception as exc:
        return {"valid": False, "error": str(exc)}


def _parameter_value(value: Any) -> Any:
    try:
        if isinstance(value, FreeCAD.Units.Quantity):
            return round(float(value.Value), 6)
        if isinstance(value, (bool, int, float, str)):
            return value
        return str(value)
    except Exception:
        return str(value)


def parameters(obj) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for name in list(getattr(obj, "PropertiesList", [])):
        if name in ("Label", "Shape", "Base", "Tool", "Profile", "Support", "AttachmentSupport", "Placement"):
            continue
        if name.startswith("MCP"):
            continue
        try:
            type_id = obj.getTypeIdOfProperty(name)
        except Exception:
            continue
        if type_id not in _PARAMETER_TYPES:
            continue
        try:
            result[name] = _parameter_value(getattr(obj, name))
        except Exception:
            continue
        if len(result) >= 30:
            result["_truncated"] = True
            break
    return result


def placement(obj) -> dict[str, Any] | None:
    try:
        value = obj.Placement
    except Exception:
        return None
    rotation = value.Rotation
    axis = rotation.Axis
    return {
        "position": [round(value.Base.x, 6), round(value.Base.y, 6), round(value.Base.z, 6)],
        "axis": [round(axis.x, 6), round(axis.y, 6), round(axis.z, 6)],
        "angle_deg": round(math.degrees(rotation.Angle), 6),
    }


def object_summary(obj, include_shape: bool) -> dict[str, Any]:
    data: dict[str, Any] = {
        "name": obj.Name,
        "label": obj.Label,
        "type": obj.TypeId,
        "parent": None,
        "visible": None,
    }
    try:
        view = obj.ViewObject
        if view is not None:
            data["visible"] = bool(view.Visibility)
    except Exception:
        pass
    if include_shape:
        shape = getattr(obj, "Shape", None)
        data["shape"] = shape_summary(shape) if shape is not None else None
    value = placement(obj)
    if value is not None:
        data["placement"] = value
    data["parameters"] = parameters(obj)
    return data


def build_tree(doc, objects: list[dict[str, Any]]) -> list[dict[str, Any]]:
    names = {item["name"] for item in objects}
    parent: dict[str, str] = {}

    for obj in doc.Objects:
        try:
            group = getattr(obj, "Group", None)
            if group:
                for child in group:
                    if child.Name in names:
                        parent.setdefault(child.Name, obj.Name)
        except Exception:
            pass
        try:
            origin = getattr(obj, "Origin", None)
            if origin is not None and origin.Name in names:
                parent.setdefault(origin.Name, obj.Name)
                for feature in getattr(origin, "OriginFeatures", []):
                    if feature.Name in names:
                        parent.setdefault(feature.Name, origin.Name)
        except Exception:
            pass

    for item in objects:
        item["parent"] = parent.get(item["name"])

    children: dict[str | None, list[str]] = {}
    for name in names:
        children.setdefault(parent.get(name), []).append(name)
    for items in children.values():
        items.sort()

    by_name = {item["name"]: item for item in objects}

    def node(name: str, visiting: set[str]) -> dict[str, Any]:
        item = by_name[name]
        result = {"name": item["name"], "label": item["label"], "type": item["type"], "children": []}
        if name in visiting:
            result["cycle"] = True
            return result
        visiting.add(name)
        for child in children.get(name, []):
            result["children"].append(node(child, visiting))
        visiting.remove(name)
        return result

    return [node(name, set()) for name in children.get(None, [])]
