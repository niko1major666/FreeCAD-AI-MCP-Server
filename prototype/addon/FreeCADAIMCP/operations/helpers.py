"""Shared helpers for operation handlers: transactions, serialization, paths."""
from __future__ import annotations

import math
import os
from functools import wraps
from pathlib import Path
from typing import Any, Callable

import FreeCAD  # type: ignore

from ..protocol import CONFLICT, INVALID_PARAMS, ProtocolError


def mutating(label: str | None = None):
    """Run a handler inside an automatic, explicit or preview transaction."""

    def decorator(fn: Callable[[Any, dict[str, Any]], Any]):
        @wraps(fn)
        def wrapper(ctx, params: dict[str, Any]):
            doc = ctx.active_document(params.get("document"))
            dry_run = bool(params.get("dry_run", False))
            tx_label = label or fn.__name__.replace("_", ".")
            result, tx = ctx.transactions.run(doc, tx_label, lambda: fn(ctx, params), dry_run=dry_run)
            if result is None:
                result = {}
            if isinstance(result, dict):
                result.setdefault("_transaction", tx)
            return result

        return wrapper

    return decorator


def object_summary(obj, include_shape: bool = False, include_properties: bool = False) -> dict[str, Any]:
    data: dict[str, Any] = {"name": obj.Name, "label": obj.Label, "type": obj.TypeId}
    view = getattr(obj, "ViewObject", None)
    if view is not None:
        try:
            data["visible"] = bool(view.Visibility)
        except Exception:
            pass
    shape = getattr(obj, "Shape", None)
    if include_shape and shape is not None:
        try:
            if not shape.isNull():
                bbox = shape.BoundBox
                data["shape"] = {
                    "volume": round(float(shape.Volume), 6),
                    "area": round(float(shape.Area), 6),
                    "solids": len(shape.Solids),
                    "faces": len(shape.Faces),
                    "edges": len(shape.Edges),
                    "vertices": len(shape.Vertexes),
                    "bbox": {
                        "x": [round(bbox.XMin, 6), round(bbox.XMax, 6)],
                        "y": [round(bbox.YMin, 6), round(bbox.YMax, 6)],
                        "z": [round(bbox.ZMin, 6), round(bbox.ZMax, 6)],
                    },
                }
        except Exception as exc:
            data["shape_error"] = str(exc)
    if include_properties:
        data["properties"] = properties_summary(obj)
    return data


def properties_summary(obj, limit: int = 80) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for name in list(getattr(obj, "PropertiesList", []))[:limit]:
        try:
            type_id = obj.getTypeIdOfProperty(name)
        except Exception:
            type_id = ""
        if name == "Shape":
            value: Any = "<Shape>"
        else:
            try:
                value = to_jsonable(getattr(obj, name))
            except Exception as exc:
                value = f"<unreadable: {exc}>"
        result.append({"name": name, "type": type_id, "value": value})
    return result


def document_summary(doc) -> dict[str, Any]:
    return {
        "name": doc.Name,
        "label": doc.Label,
        "file": doc.FileName,
        "active": bool(FreeCAD.ActiveDocument and FreeCAD.ActiveDocument.Name == doc.Name),
        "undo_mode": int(getattr(doc, "UndoMode", 0)),
        "undo_names": list(getattr(doc, "UndoNames", [])),
        "object_count": len(doc.Objects),
    }


def selection_summary() -> list[dict[str, Any]]:
    if not FreeCAD.GuiUp:
        return []
    try:
        import FreeCADGui  # type: ignore

        result = []
        for sel in FreeCADGui.Selection.getSelectionEx():
            result.append(
                {
                    "object": getattr(sel, "ObjectName", None) or sel.Object.Name,
                    "sub_elements": list(sel.SubElementNames),
                }
            )
        return result
    except Exception:
        return []


def placement_to_dict(placement) -> dict[str, Any]:
    rotation = placement.Rotation
    axis = rotation.Axis
    return {
        "position": [round(placement.Base.x, 6), round(placement.Base.y, 6), round(placement.Base.z, 6)],
        "axis": [round(axis.x, 6), round(axis.y, 6), round(axis.z, 6)],
        "angle_deg": round(math.degrees(rotation.Angle), 6),
    }


def to_jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value if len(value) <= 500 else value[:500] + "..."
    if isinstance(value, FreeCAD.Vector):
        return [round(value.x, 6), round(value.y, 6), round(value.z, 6)]
    if isinstance(value, FreeCAD.Placement):
        return placement_to_dict(value)
    if isinstance(value, FreeCAD.Rotation):
        return {
            "axis": [round(value.Axis.x, 6), round(value.Axis.y, 6), round(value.Axis.z, 6)],
            "angle_deg": round(math.degrees(value.Angle), 6),
        }
    if isinstance(value, FreeCAD.BoundBox):
        return {
            "x": [round(value.XMin, 6), round(value.XMax, 6)],
            "y": [round(value.YMin, 6), round(value.YMax, 6)],
            "z": [round(value.ZMin, 6), round(value.ZMax, 6)],
        }
    if isinstance(value, FreeCAD.Units.Quantity):
        return {"value": round(float(value.Value), 6), "text": str(value)}
    if isinstance(value, (list, tuple, set)):
        return [to_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): to_jsonable(item) for key, item in value.items()}
    try:
        return str(value)
    except Exception:
        return "<unserializable>"


def vector(value: Any, default: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> tuple[float, float, float]:
    if value is None:
        value = default
    if isinstance(value, dict):
        return (float(value.get("x", 0.0)), float(value.get("y", 0.0)), float(value.get("z", 0.0)))
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        return (float(value[0]), float(value[1]), float(value[2]))
    raise ProtocolError(INVALID_PARAMS, "Expected a 3D vector as [x, y, z] or {x, y, z}")


def apply_placement(obj, spec: dict[str, Any] | None) -> None:
    if not spec:
        return
    position = vector(spec.get("position"), (0.0, 0.0, 0.0))
    rotation = FreeCAD.Rotation()
    rot_spec = spec.get("rotation")
    if isinstance(rot_spec, dict):
        if "axis" in rot_spec:
            axis = vector(rot_spec.get("axis"), (0.0, 0.0, 1.0))
            angle = float(rot_spec.get("angle_deg", rot_spec.get("angle", 0.0)))
            rotation = FreeCAD.Rotation(FreeCAD.Vector(*axis), angle)
        elif "euler" in rot_spec:
            euler = vector(rot_spec.get("euler"))
            rotation = FreeCAD.Rotation(euler[0], euler[1], euler[2])
        elif "quaternion" in rot_spec:
            quat = rot_spec["quaternion"]
            rotation = FreeCAD.Rotation(float(quat[0]), float(quat[1]), float(quat[2]), float(quat[3]))
    obj.Placement = FreeCAD.Placement(FreeCAD.Vector(*position), rotation)


def require_confirm(params: dict[str, Any], action: str) -> None:
    if not bool(params.get("confirm", False)):
        raise ProtocolError(
            CONFLICT,
            f"{action} requires confirm=true",
            {"action": action, "hint": "This is a destructive operation; pass confirm=true to proceed."},
        )


def require_path(path: Any, extensions: set[str] | None = None) -> str:
    if not isinstance(path, str) or not path.strip():
        raise ProtocolError(INVALID_PARAMS, "A file path is required")
    resolved = Path(path).expanduser()
    if not resolved.is_absolute():
        raise ProtocolError(INVALID_PARAMS, f"Path must be absolute: {path}")
    if extensions is not None and resolved.suffix.lower() not in extensions:
        raise ProtocolError(
            INVALID_PARAMS,
            f"Unsupported file extension: {resolved.suffix}",
            {"allowed": sorted(extensions)},
        )
    return str(resolved)


def ensure_parent(path: str) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)


def ensure_can_write(path: str, overwrite: bool) -> None:
    if os.path.exists(path) and not overwrite:
        raise ProtocolError(
            CONFLICT,
            f"File already exists: {path}",
            {"hint": "Pass overwrite=true to replace it."},
        )
