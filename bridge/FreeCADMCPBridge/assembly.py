"""Phase 3B placement-first assembly operations.

The MCP server compiles an AssemblySpec into explicit per-part placements and
semantic joint records (no Face/Edge indices in public inputs). This module
only executes that compiled payload:

* ``assembly.geometry`` inspects existing part shapes and returns port frames in
  the exact injection contract used by the Phase 3A compiler
  (``{ref: {port: {origin, z, x, subelement}}}``).
* ``assembly.create`` creates/updates an ``Assembly::AssemblyObject`` container,
  groups the declared parts and applies the compiled placements.
* ``assembly.add_joint`` records a compiled joint and re-applies placements.
* ``assembly.solve`` re-applies the stored placement solution and verifies it.
* ``assembly.inspect`` / ``assembly.list`` report parts, joints and solver state.

Phase 3B is deliberately placement-only: no native JointGroup constraints are
created and the native solver is never called.
"""
from __future__ import annotations

import json
import os
import sys
import time
from typing import Any

import FreeCAD  # type: ignore

from .inspect_utils import placement as placement_dict
from .inspect_utils import shape_summary
from .protocol import (
    CONFLICT,
    INVALID_PARAMS,
    NOT_FOUND,
    NO_DOCUMENT,
    OPERATION_FAILED,
    UNSUPPORTED,
    ProtocolError,
)
from .registry import method

Vec3 = tuple[float, float, float]

_ASSEMBLY_TYPE = "Assembly::AssemblyObject"
_JOINT_GROUP_TYPE = "Assembly::JointGroup"
_DEFAULT_PORTS = (
    "topmost_planar_face",
    "bottommost_planar_face",
    "hole_axis",
    "cylindrical_face",
)
_POS_TOL = 1e-4
_SOLVER_PREFIXES = (
    "ASSEMBLY_MATE_NOT_SOLVED",
    "ASSEMBLY_GEOMETRY_UNAVAILABLE",
    "ASSEMBLY_METADATA_MISSING",
    "CONTACT_",
    "PLANE_",
    "AXIS_",
    "PLACEMENT_MISMATCH",
    "PART_MISSING",
    "GEOMETRY_",
)


# --------------------------------------------------------------------------- errors
def _fail(code: int, message: str, *, suggestion: str | None = None, retryable: bool = False, **extra: Any):
    data = dict(extra)
    if suggestion:
        data["suggestion"] = suggestion
    data["retryable"] = retryable
    raise ProtocolError(code, message, data)


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


# --------------------------------------------------------------------------- vector math
def _vec(value: Any) -> Vec3:
    if value is None:
        return (0.0, 0.0, 0.0)
    if all(hasattr(value, attr) for attr in ("x", "y", "z")):
        return (float(value.x), float(value.y), float(value.z))
    return (float(value[0]), float(value[1]), float(value[2]))


def _add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _scale(a: Vec3, factor: float) -> Vec3:
    return (a[0] * factor, a[1] * factor, a[2] * factor)


def _dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _norm(a: Vec3) -> float:
    return _dot(a, a) ** 0.5


def _normalize(a: Vec3) -> Vec3:
    length = _norm(a)
    if length < 1e-12:
        return (0.0, 0.0, 0.0)
    return _scale(a, 1.0 / length)


def _canonical_axis(a: Vec3) -> Vec3:
    """Make cylinder axes deterministic regardless of face orientation."""
    for component in a:
        if abs(component) > 1e-9:
            return a if component > 0 else _scale(a, -1.0)
    return a


def _distance_point_line(point: Vec3, origin: Vec3, direction: Vec3) -> float:
    delta = _sub(point, origin)
    projection = _scale(direction, _dot(delta, direction))
    return _norm(_sub(delta, projection))


def _round(value: Any, digits: int = 9) -> float:
    return round(float(value), digits) + 0.0


def _vec_list(value: Vec3) -> list[float]:
    return [_round(component) for component in value]
# --------------------------------------------------------------------------- document helpers
def _doc_info(doc) -> dict[str, Any]:
    active = FreeCAD.ActiveDocument.Name if FreeCAD.ActiveDocument else None
    return {
        "name": doc.Name,
        "label": doc.Label,
        "active": active,
        "object_count": len(doc.Objects),
    }


def _document(name: str | None = None):
    if name:
        doc = FreeCAD.getDocument(str(name))
        if doc is None:
            _fail(
                NOT_FOUND,
                f"Document not found: {name}",
                suggestion="Call document_list first and use a returned document Name.",
            )
        return doc
    doc = FreeCAD.ActiveDocument
    if doc is None:
        _fail(
            NO_DOCUMENT,
            "No active document. Open or create a document first.",
            suggestion="Call document_list or model_create before assembly_create.",
        )
    return doc


def _resolve_source(doc, source: str):
    obj = doc.getObject(str(source))
    if obj is not None:
        return obj
    matches = [item for item in doc.Objects if str(item.Label) == str(source)]
    if len(matches) == 1:
        return matches[0]
    available = ", ".join(sorted(item.Name for item in doc.Objects)[:30])
    _fail(
        NOT_FOUND,
        f"Part source {source!r} was not found in document {doc.Name!r}.",
        suggestion=(
            "Create the part first (model_create) or pass parts[].source as an existing "
            f"object Name/Label. Known objects: {available or '<none>'}."
        ),
    )


def _assembly_object(doc, name: str):
    if not name:
        _fail(
            INVALID_PARAMS,
            "assembly is required.",
            suggestion="Call assembly_list and pass the returned assembly name.",
        )
    obj = doc.getObject(str(name))
    if obj is None:
        _fail(
            NOT_FOUND,
            f"Assembly {name!r} was not found in document {doc.Name!r}.",
            suggestion="Call assembly_list or assembly_create first.",
        )
    if obj.TypeId != _ASSEMBLY_TYPE:
        _fail(
            CONFLICT,
            f"Object {name!r} is a {obj.TypeId}, not an assembly container.",
            suggestion="Pass the Name of an Assembly::AssemblyObject returned by assembly_list.",
        )
    return obj


def _group_parts(assembly) -> list[Any]:
    result = []
    for child in list(getattr(assembly, "Group", []) or []):
        if getattr(child, "TypeId", "") != _JOINT_GROUP_TYPE:
            result.append(child)
    return result


def _add_to_group(assembly, obj) -> bool:
    try:
        if obj in list(getattr(assembly, "Group", []) or []):
            return False
    except Exception:
        pass
    try:
        parent = obj.getParentGroup()
    except Exception:
        parent = None
    if parent is not None and parent is not assembly and getattr(parent, "TypeId", "") == _ASSEMBLY_TYPE:
        _fail(
            CONFLICT,
            f"Object {obj.Name} already belongs to assembly {parent.Name}.",
            suggestion="A part can be a member of one assembly container at a time.",
        )
    try:
        assembly.addObject(obj)
    except Exception as exc:
        _fail(
            OPERATION_FAILED,
            f"Could not add {obj.Name} to assembly {assembly.Name}: {exc}",
            suggestion="Check that the object is a Part::Feature or PartDesign::Body with a valid shape.",
        )
    return True


def _ensure_joint_group(assembly):
    """Keep the standard Joints group for GUI compatibility; return the group."""
    try:
        for child in list(getattr(assembly, "Group", []) or []):
            if getattr(child, "TypeId", "") == _JOINT_GROUP_TYPE:
                return child
    except Exception:
        pass
    try:
        return assembly.newObject(_JOINT_GROUP_TYPE, "Joints")
    except Exception:
        return None

# --------------------------------------------------------------------------- placements
def _freecad_placement(raw: dict[str, Any] | None):
    raw = raw or {}
    position = _vec(raw.get("position") or (0.0, 0.0, 0.0))
    axis = _vec(raw.get("axis") or (0.0, 0.0, 1.0))
    if _norm(axis) < 1e-12:
        axis = (0.0, 0.0, 1.0)
    angle = float(raw.get("angle_deg") or 0.0)
    return FreeCAD.Placement(
        FreeCAD.Vector(*position),
        FreeCAD.Rotation(FreeCAD.Vector(*axis), angle),
    )


def _normalise_placement(raw: dict[str, Any] | None) -> dict[str, Any]:
    if not raw:
        return {"position": [0.0, 0.0, 0.0], "axis": [0.0, 0.0, 1.0], "angle_deg": 0.0}
    position = _vec(raw.get("position") or (0.0, 0.0, 0.0))
    axis = _vec(raw.get("axis") or (0.0, 0.0, 1.0))
    if _norm(axis) < 1e-12:
        axis = (0.0, 0.0, 1.0)
    axis = _normalize(axis)
    return {
        "position": _vec_list(position),
        "axis": _vec_list(axis),
        "angle_deg": _round(raw.get("angle_deg") or 0.0),
    }


def _placement_of(obj) -> dict[str, Any] | None:
    value = placement_dict(obj)
    if value is None:
        return None
    return _normalise_placement(value)


def _is_identity(raw: dict[str, Any] | None) -> bool:
    placement = _normalise_placement(raw)
    return placement["position"] == [0.0, 0.0, 0.0] and placement["angle_deg"] == 0.0


def _apply_placement(obj, raw: dict[str, Any] | None) -> None:
    try:
        obj.Placement = _freecad_placement(raw)
    except Exception as exc:
        _fail(
            OPERATION_FAILED,
            f"Failed to apply placement to {obj.Name}: {exc}",
            suggestion=(
                "Pass numeric position/axis/angle_deg values and use a part object "
                "that supports the Placement property."
            ),
        )


def _same_placement(expected: dict[str, Any] | None, obj) -> bool:
    try:
        target = _freecad_placement(expected)
        actual = obj.Placement
    except Exception:
        return False
    if _norm(_sub(_vec(target.Base), _vec(actual.Base))) > _POS_TOL:
        return False
    try:
        first = [float(value) for value in target.Rotation.Q]
        second = [float(value) for value in actual.Rotation.Q]
    except Exception:
        return False
    if len(first) != 4 or len(second) != 4:
        return False
    dot = abs(sum(a * b for a, b in zip(first, second)))
    return dot >= 1.0 - 1e-7

# --------------------------------------------------------------------------- metadata
_META_PROPERTIES = (
    ("MCPParts", "Assembly parts (JSON)"),
    ("MCPJoints", "Assembly joints (JSON)"),
    ("MCPBackend", "Assembly backend (placement)"),
    ("MCPWarnings", "Assembly compiler/solver warnings (JSON)"),
)


def _load_json(obj, name: str, default: Any):
    try:
        raw = getattr(obj, name, None)
    except Exception:
        return default
    if not raw:
        return default
    try:
        value = json.loads(raw)
    except Exception:
        return default
    return value


def _read_meta(assembly) -> tuple[list[dict], list[dict], str, list[str]]:
    parts = _load_json(assembly, "MCPParts", [])
    joints = _load_json(assembly, "MCPJoints", [])
    warnings = _load_json(assembly, "MCPWarnings", [])
    backend = str(getattr(assembly, "MCPBackend", "") or "placement")
    if backend not in ("placement", "auto", "native"):
        backend = "placement"
    return (
        [item for item in parts if isinstance(item, dict)],
        [item for item in joints if isinstance(item, dict)],
        backend,
        [str(item) for item in warnings if isinstance(item, str)],
    )


def _write_meta(assembly, parts: list[dict], joints: list[dict], backend: str, warnings: list[str]) -> None:
    try:
        for name, description in _META_PROPERTIES:
            if name not in list(getattr(assembly, "PropertiesList", []) or []):
                assembly.addProperty("App::PropertyString", name, "MCP", description)
        assembly.MCPParts = json.dumps(parts, ensure_ascii=False)
        assembly.MCPJoints = json.dumps(joints, ensure_ascii=False)
        assembly.MCPBackend = backend
        assembly.MCPWarnings = json.dumps(warnings, ensure_ascii=False)
    except Exception as exc:
        _fail(
            OPERATION_FAILED,
            f"Could not store assembly metadata on {assembly.Name}: {exc}",
            suggestion="Use a FreeCAD 1.0 build where Assembly containers accept custom properties.",
        )


def _sanitize_joint(joint: dict[str, Any]) -> dict[str, Any]:
    data = dict(joint)
    for side in ("a", "b"):
        value = data.get(side)
        if isinstance(value, dict):
            data[side] = {key: item for key, item in value.items() if key != "subelement"}
    return data


def _assembly_info(assembly) -> dict[str, Any]:
    return {"name": assembly.Name, "label": assembly.Label, "type": assembly.TypeId}


def _actual_placements(doc, records: list[dict]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for record in records:
        obj = doc.getObject(record.get("source"))
        if obj is None:
            continue
        value = _placement_of(obj)
        record["placement"] = value
        result[record["ref"]] = value
    return result


def _verify_records(doc, records: list[dict], expected: dict[str, Any] | None) -> list[str]:
    warnings: list[str] = []
    for record in records:
        obj = doc.getObject(record.get("source"))
        if obj is None:
            warnings.append(f"PART_MISSING:{record.get('ref')}")
            continue
        raw = (expected or {}).get(record.get("ref")) or record.get("placement")
        if raw is not None and not _same_placement(raw, obj):
            warnings.append(f"PLACEMENT_MISMATCH:{record.get('ref')}")
    return warnings


def _solver_relevant(warnings: list[str]) -> list[str]:
    return [warning for warning in warnings if warning.startswith(_SOLVER_PREFIXES)]


def _solver(backend: str, warnings: list[str]) -> dict[str, Any]:
    return {
        "status": "partial" if _solver_relevant(warnings) else "solved",
        "backend": backend,
        "iterations": 0,
    }
# --------------------------------------------------------------------------- geometry inspection
def _face_centroid(face) -> Vec3:
    try:
        return _vec(face.CenterOfMass)
    except Exception:
        try:
            return _vec(face.BoundBox.Center)
        except Exception:
            return (0.0, 0.0, 0.0)


def _face_normal(face) -> Vec3 | None:
    try:
        normal = _normalize(_vec(face.normalAt(0.5, 0.5)))
        if _norm(normal) > 1e-12:
            return normal
    except Exception:
        pass
    try:
        surface = face.Surface
        if type(surface).__name__ == "Plane":
            normal = _normalize(_vec(surface.Axis))
            if _norm(normal) > 1e-12:
                return normal
    except Exception:
        pass
    return None


def _x_hint(z: Vec3) -> Vec3:
    hint = (1.0, 0.0, 0.0) if abs(z[0]) < 0.9 else (0.0, 1.0, 0.0)
    projected = _sub(hint, _scale(z, _dot(hint, z)))
    if _norm(projected) < 1e-6:
        projected = _sub((0.0, 1.0, 0.0), _scale(z, _dot((0.0, 1.0, 0.0), z)))
    return _normalize(projected)


def _planar_faces(shape) -> list[dict[str, Any]]:
    faces: list[dict[str, Any]] = []
    for index, face in enumerate(shape.Faces, start=1):
        try:
            if type(face.Surface).__name__ != "Plane":
                continue
        except Exception:
            continue
        normal = _face_normal(face)
        if normal is None:
            continue
        try:
            area = float(face.Area)
        except Exception:
            area = 0.0
        faces.append(
            {
                "index": index,
                "face": face,
                "normal": normal,
                "centroid": _face_centroid(face),
                "area": area,
            }
        )
    return faces


def _cylindrical_faces(shape) -> list[dict[str, Any]]:
    faces: list[dict[str, Any]] = []
    for index, face in enumerate(shape.Faces, start=1):
        try:
            surface = face.Surface
            if type(surface).__name__ != "Cylinder":
                continue
            axis = _canonical_axis(_normalize(_vec(surface.Axis)))
            if _norm(axis) < 1e-12:
                continue
            origin = _vec(getattr(surface, "Center", None) or _face_centroid(face))
            radius = float(getattr(surface, "Radius", 0.0) or 0.0)
            length = float(getattr(face.BoundBox, "DiagonalLength", 0.0) or 0.0)
        except Exception:
            continue
        faces.append(
            {
                "index": index,
                "face": face,
                "axis": axis,
                "origin": origin,
                "radius": radius,
                "length": length,
                "centroid": _face_centroid(face),
            }
        )
    return faces


def _select_planar(faces: list[dict], sign: float) -> dict | None:
    z = (0.0, 0.0, 1.0)
    candidates = [face for face in faces if sign * _dot(face["normal"], z) > 0.99]
    if not candidates:
        return None
    candidates.sort(key=lambda face: (-face["area"], -sign * face["centroid"][2], face["index"]))
    return candidates[0]


def _select_small_hole(faces: list[dict]) -> dict | None:
    if not faces:
        return None
    return sorted(faces, key=lambda face: (face["radius"], -face["length"], face["index"]))[0]


def _select_widest_cylinder(faces: list[dict]) -> dict | None:
    if not faces:
        return None
    return sorted(faces, key=lambda face: (-face["radius"], -face["length"], face["index"]))[0]


def _select_longest_cylinder(faces: list[dict]) -> dict | None:
    if not faces:
        return None
    return sorted(faces, key=lambda face: (-face["length"], -face["radius"], face["index"]))[0]


def _find_feature(doc, part_obj, name: str):
    obj = doc.getObject(str(name))
    if obj is not None:
        return obj
    local = [part_obj] + list(getattr(part_obj, "Group", []) or [])
    for item in local:
        if getattr(item, "Name", None) == name or getattr(item, "Label", None) == name:
            return item
    for item in doc.Objects:
        if getattr(item, "Name", None) == name or getattr(item, "Label", None) == name:
            return item
    lowered = str(name).lower()
    for item in doc.Objects:
        if str(getattr(item, "Label", "")).lower() == lowered or str(getattr(item, "Name", "")).lower() == lowered:
            return item
    return None


def _feature_center(feature) -> Vec3:
    try:
        shape = getattr(feature, "Shape", None)
        if shape is not None and not shape.isNull():
            bbox = shape.BoundBox
            if bbox.isValid():
                return _vec(bbox.Center)
    except Exception:
        pass
    try:
        return _vec(feature.Placement.Base)
    except Exception:
        return (0.0, 0.0, 0.0)


def _select_named_planar(faces: list[dict], center: Vec3) -> tuple[dict | None, bool]:
    if not faces:
        return None, False
    up = [face for face in faces if face["normal"][2] > 0.99]
    pool = up or faces
    scored: list[tuple] = []
    for face in pool:
        delta = _sub(center, face["centroid"])
        plane_distance = abs(_dot(face["normal"], delta))
        projected = _sub(center, _scale(face["normal"], _dot(face["normal"], delta)))
        in_plane = _norm(_sub(projected, face["centroid"]))
        scored.append(
            (
                round(in_plane, 6),
                -round(face["centroid"][2], 6),
                -face["area"],
                face["index"],
                plane_distance,
                face,
            )
        )
    scored.sort(key=lambda item: item[:4])
    ambiguous = len(scored) > 1 and scored[0][0] == scored[1][0] and scored[0][1] == scored[1][1]
    return scored[0][5], ambiguous


def _select_named_cylinder(faces: list[dict], center: Vec3) -> tuple[dict | None, bool]:
    if not faces:
        return None, False
    scored: list[tuple] = []
    for face in faces:
        distance = _distance_point_line(center, face["origin"], face["axis"])
        scored.append((round(distance, 6), -face["length"], -face["radius"], face["index"], face))
    scored.sort(key=lambda item: item[:4])
    ambiguous = len(scored) > 1 and scored[0][0] == scored[1][0]
    return scored[0][4], ambiguous

def _inverse_placement(obj):
    try:
        return obj.Placement.inverse()
    except Exception:
        return FreeCAD.Placement()


def _local_point(inverse, point: Vec3) -> Vec3:
    try:
        return _vec(inverse.multVec(FreeCAD.Vector(*point)))
    except Exception:
        return point


def _local_direction(inverse, direction: Vec3) -> Vec3:
    try:
        return _normalize(_vec(inverse.Rotation.multVec(FreeCAD.Vector(*direction))))
    except Exception:
        return _normalize(direction)


def _port_entry(
    face_info: dict,
    normal: Vec3,
    origin: Vec3,
    inverse,
    radius: float | None = None,
) -> dict[str, Any]:
    z = _local_direction(inverse, normal)
    entry: dict[str, Any] = {
        "origin": _vec_list(_local_point(inverse, origin)),
        "z": _vec_list(z),
        "x": _vec_list(_x_hint(z)),
        "subelement": f"Face{face_info['index']}",
        "evidence": {
            "surface": "cylinder" if radius is not None else "plane",
            "area": _round(getattr(face_info["face"], "Area", 0.0)),
            "centroid": _vec_list(_local_point(inverse, face_info["centroid"])),
        },
    }
    if radius is not None:
        entry["evidence"]["radius"] = _round(radius)
    return entry


def _ports_for_part(doc, part_obj, ref: str, requested: list[str]) -> tuple[dict[str, Any], list[str]]:
    try:
        shape = getattr(part_obj, "Shape", None)
    except Exception:
        shape = None
    if shape is None:
        return {}, [f"GEOMETRY_NO_SHAPE:{ref}"]
    try:
        if shape.isNull():
            return {}, [f"GEOMETRY_NO_SHAPE:{ref}"]
    except Exception:
        pass

    planar: list[dict] | None = None
    cylinders: list[dict] | None = None
    ports: dict[str, Any] = {}
    warnings: list[str] = []
    # FreeCAD's Shape already carries the object's Placement; the 3A compiler
    # expects part-local port frames and composes them with placement itself.
    inverse = _inverse_placement(part_obj)

    def planar_faces() -> list[dict]:
        nonlocal planar
        if planar is None:
            planar = _planar_faces(shape)
        return planar

    def cylindrical_faces() -> list[dict]:
        nonlocal cylinders
        if cylinders is None:
            cylinders = _cylindrical_faces(shape)
        return cylinders

    for key in _dedupe([str(item) for item in requested]):
        entry = None
        try:
            if key == "topmost_planar_face":
                info = _select_planar(planar_faces(), 1.0)
                if info is not None:
                    entry = _port_entry(info, info["normal"], info["centroid"], inverse)
            elif key == "bottommost_planar_face":
                info = _select_planar(planar_faces(), -1.0)
                if info is not None:
                    entry = _port_entry(info, info["normal"], info["centroid"], inverse)
            elif key == "hole_axis":
                info = _select_small_hole(cylindrical_faces())
                if info is not None:
                    entry = _port_entry(info, info["axis"], info["origin"], inverse, info["radius"])
            elif key == "cylindrical_face":
                info = _select_widest_cylinder(cylindrical_faces())
                if info is not None:
                    entry = _port_entry(info, info["axis"], info["origin"], inverse, info["radius"])
            elif key == "pin_axis":
                feature = None
                candidates = [part_obj] + list(getattr(part_obj, "Group", []) or [])
                for item in candidates:
                    text = f"{getattr(item, 'Name', '')} {getattr(item, 'Label', '')}".lower()
                    if "pin" in text:
                        feature = item
                        break
                if feature is not None:
                    info, ambiguous = _select_named_cylinder(cylindrical_faces(), _feature_center(feature))
                    if ambiguous:
                        warnings.append(f"PIN_AXIS_AMBIGUOUS:{ref}")
                else:
                    info = _select_longest_cylinder(cylindrical_faces())
                if info is not None:
                    entry = _port_entry(info, info["axis"], info["origin"], inverse, info["radius"])
            elif key.startswith("mount_face:"):
                name = key.split(":", 1)[1]
                feature = _find_feature(doc, part_obj, name)
                if feature is None:
                    warnings.append(f"MOUNT_FACE_NOT_FOUND:{ref}:{name}")
                else:
                    info, ambiguous = _select_named_planar(planar_faces(), _feature_center(feature))
                    if ambiguous:
                        warnings.append(f"MOUNT_FACE_AMBIGUOUS:{ref}:{name}")
                    if info is not None:
                        entry = _port_entry(info, info["normal"], info["centroid"], inverse)
            else:
                warnings.append(f"GEOMETRY_PORT_UNSUPPORTED:{ref}:{key}")
        except Exception as exc:
            warnings.append(f"GEOMETRY_PORT_ERROR:{ref}:{key}:{exc}")
            continue
        if entry is None:
            warnings.append(f"GEOMETRY_PORT_MISSING:{ref}:{key}")
        else:
            ports[key] = entry
    return ports, warnings

# --------------------------------------------------------------------------- record helpers
def _new_record(obj, ref: str, grounded: bool) -> dict[str, Any]:
    return {
        "ref": ref,
        "source": obj.Name,
        "label": obj.Label,
        "grounded": bool(grounded),
        "placement": _placement_of(obj),
    }


def _build_records(doc, assembly, raw_parts: list[dict], placements: dict[str, Any]):
    records: list[dict] = []
    modified: set[str] = set()
    warnings: list[str] = []
    by_source: dict[str, str] = {}
    for raw in raw_parts:
        if not isinstance(raw, dict):
            _fail(INVALID_PARAMS, "parts[] entries must be objects.")
        ref = str(raw.get("ref") or "")
        if not ref:
            _fail(INVALID_PARAMS, "parts[].ref is required.", suggestion="Use the ref values from the compiled AssemblySpec.")
        source = str(raw.get("source") or ref)
        obj = _resolve_source(doc, source)
        if obj.Name in by_source and by_source[obj.Name] != ref:
            warnings.append(f"DUPLICATE_SOURCE:{ref}")
        by_source[obj.Name] = ref
        if _add_to_group(assembly, obj):
            modified.add(obj.Name)
        raw_placement = placements.get(ref)
        if raw_placement is None:
            raw_placement = raw.get("placement")
            if bool(raw.get("grounded")) and _is_identity(raw_placement):
                raw_placement = _placement_of(obj)
        before = _placement_of(obj)
        _apply_placement(obj, raw_placement)
        after = _placement_of(obj)
        if before != after:
            modified.add(obj.Name)
        record = _new_record(obj, ref, bool(raw.get("grounded")))
        record["placement"] = after
        records.append(record)
    known = {record["ref"] for record in records}
    for ref in placements:
        if ref not in known:
            _fail(
                CONFLICT,
                f"placements[{ref!r}] does not match any payload part.",
                suggestion="Key placements by the same parts[].ref values used in the payload.",
            )
    return records, modified, warnings


def _merge_records(doc, assembly, existing: list[dict], incoming: list[dict], placements: dict[str, Any]):
    records = [dict(record) for record in existing if isinstance(record, dict)]
    by_ref = {record.get("ref"): record for record in records}
    modified: set[str] = set()
    warnings: list[str] = []
    for raw in incoming or []:
        if not isinstance(raw, dict):
            _fail(INVALID_PARAMS, "parts[] entries must be objects.")
        ref = str(raw.get("ref") or "")
        if not ref:
            continue
        obj = _resolve_source(doc, str(raw.get("source") or ref))
        record = by_ref.get(ref)
        if record is None:
            record = _new_record(obj, ref, bool(raw.get("grounded")))
            records.append(record)
            by_ref[ref] = record
        else:
            record["source"] = obj.Name
            record["label"] = obj.Label
            record["grounded"] = bool(raw.get("grounded", record.get("grounded", False)))
        if _add_to_group(assembly, obj):
            modified.add(obj.Name)
    for ref, raw_placement in (placements or {}).items():
        record = by_ref.get(ref)
        if record is None:
            _fail(
                CONFLICT,
                f"placements[{ref!r}] does not match any recorded assembly part.",
                suggestion="Send parts[] together with placements when calling assembly_add_joint.",
            )
        obj = doc.getObject(record.get("source"))
        if obj is None:
            _fail(NOT_FOUND, f"Recorded part {record.get('source')!r} no longer exists.")
        before = _placement_of(obj)
        _apply_placement(obj, raw_placement)
        after = _placement_of(obj)
        if before != after:
            modified.add(obj.Name)
        record["placement"] = after
    return records, modified, warnings

# --------------------------------------------------------------------------- bridge methods
@method("assembly.geometry")
def inspect_geometry(ctx, params):
    doc = _document(params.get("document"))
    raw_parts = params.get("parts") or []
    if not isinstance(raw_parts, list) or not raw_parts:
        _fail(
            INVALID_PARAMS,
            "assembly.geometry requires a non-empty parts[] array.",
            suggestion="Pass parts:[{ref, source, ports}] collected from the AssemblySpec.",
        )
    parts: dict[str, Any] = {}
    details: dict[str, Any] = {}
    warnings: list[str] = []
    for raw in raw_parts:
        if not isinstance(raw, dict):
            _fail(INVALID_PARAMS, "parts[] entries must be objects.")
        ref = str(raw.get("ref") or "")
        if not ref:
            _fail(INVALID_PARAMS, "parts[].ref is required.")
        if ref in parts:
            _fail(CONFLICT, f"Duplicate part ref {ref!r} in the geometry request.")
        source = str(raw.get("source") or ref)
        obj = _resolve_source(doc, source)
        requested = raw.get("ports")
        if requested is None:
            requested = list(_DEFAULT_PORTS)
        if not isinstance(requested, list):
            _fail(INVALID_PARAMS, f"parts[{ref!r}].ports must be an array of semantic port names.")
        ports, part_warnings = _ports_for_part(doc, obj, ref, requested)
        parts[ref] = ports
        details[ref] = {
            "source": obj.Name,
            "label": obj.Label,
            "type": obj.TypeId,
            "placement": _placement_of(obj),
            "shape": shape_summary(getattr(obj, "Shape", None)),
            "warnings": part_warnings,
        }
        warnings.extend(part_warnings)
    return {
        "ok": True,
        "document": _doc_info(doc),
        "parts": parts,
        "details": details,
        "warnings": _dedupe(warnings),
        "objects_created": [],
        "objects_modified": [],
    }

def _native_joint_module():
    folder = os.path.join(FreeCAD.getResourceDir(), "Mod", "Assembly")
    if folder not in sys.path:
        sys.path.insert(0, folder)
    try:
        import JointObject  # type: ignore
    except Exception as exc:
        _fail(
            UNSUPPORTED,
            f"FreeCAD Assembly JointObject is not importable: {exc}",
            suggestion="Use FreeCAD 1.0 with the Assembly workbench installed.",
        )
    return JointObject


def _native_face_vertex(obj, entry: dict) -> tuple[str, str]:
    face_name = str(entry.get("subelement") or "")
    if not face_name.startswith("Face") or not face_name[4:].isdigit():
        _fail(
            UNSUPPORTED,
            f"Native joint requires a resolved planar/cylindrical face, got {face_name!r}.",
            suggestion="Re-run assembly.geometry and use backend='placement' if the port has no face.",
        )
    index = int(face_name[4:])
    try:
        obj.Shape.Faces[index - 1]
    except Exception as exc:
        _fail(
            OPERATION_FAILED,
            f"{obj.Name} has no {face_name}: {exc}",
            suggestion="Topology changed; re-run assembly.geometry before solving.",
        )
    # Passing the face as the vertex selects face.CenterOfGravity in
    # UtilsAssembly.findPlacement, giving a deterministic centered contact.
    face_path = f"{obj.Name}.{face_name}"
    return face_path, face_path


def _native_reference(assembly, obj, entry: dict):
    face_path, vertex_path = _native_face_vertex(obj, entry)
    return [assembly, [face_path, vertex_path]]


def _clear_native_joint_objects(doc, group, names: list[str], *, include_grounds: bool = False) -> None:
    targets = {str(name) for name in names if name}
    if group is None:
        return
    for obj in list(getattr(group, "Group", []) or []):
        if getattr(obj, "TypeId", "") != "App::FeaturePython":
            continue
        if obj.Name in targets or (include_grounds and obj.Name.startswith("Ground_")):
            try:
                doc.removeObject(obj.Name)
            except Exception:
                pass
    doc.recompute()


def _native_build(doc, assembly, records: list[dict], joints: list[dict], *, ground: bool = True):
    """Create GroundedJoint + Fixed joints and let setJointConnectors/preSolve move parts."""
    JointObject = _native_joint_module()
    group = _ensure_joint_group(assembly)
    if group is None:
        _fail(UNSUPPORTED, f"Could not create a JointGroup in {assembly.Name}.")
    by_ref = {}
    for record in records:
        obj = doc.getObject(record.get("source"))
        if obj is None:
            _fail(NOT_FOUND, f"Recorded part {record.get('source')!r} no longer exists.")
        by_ref[record["ref"]] = obj
    before = {ref: _placement_of(obj) for ref, obj in by_ref.items()}
    created: list[str] = []
    grounded: list[str] = []
    if ground:
        for record in records:
            if not record.get("grounded"):
                continue
            part = by_ref[record["ref"]]
            ground_obj = group.newObject("App::FeaturePython", f"Ground_{record['ref']}")
            JointObject.GroundedJoint(ground_obj, part)
            created.append(ground_obj.Name)
            grounded.append(record["ref"])
    if not joints:
        doc.recompute()
        return created, {}, 0, before, grounded
    for joint in joints:
        side_a = joint.get("a") or {}
        side_b = joint.get("b") or {}
        part_a = by_ref.get(side_a.get("part"))
        part_b = by_ref.get(side_b.get("part"))
        if part_a is None or part_b is None:
            _fail(
                CONFLICT,
                f"Native joint {joint.get('name')!r} references an unknown part.",
                details={"a": side_a.get("part"), "b": side_b.get("part")},
            )
        joint_obj = group.newObject("App::FeaturePython", str(joint.get("name") or "Joint"))
        JointObject.Joint(joint_obj, JointObject.JointTypes.index("Fixed"))
        refs = [
            _native_reference(assembly, part_a, side_a),
            _native_reference(assembly, part_b, side_b),
        ]
        try:
            joint_obj.Proxy.setJointConnectors(joint_obj, refs)
        except Exception as exc:
            _fail(
                OPERATION_FAILED,
                f"Native joint {joint.get('name')!r} failed: {exc}",
                suggestion="Check face/vertex paths; keep backend='placement' as fallback.",
                details={"a": refs[0][1], "b": refs[1][1]},
            )
        created.append(joint_obj.Name)
    doc.recompute()
    status_code = int(assembly.solve())
    doc.recompute()
    moved: dict[str, dict] = {}
    for record in records:
        if record.get("grounded"):
            continue
        obj = by_ref[record["ref"]]
        old = before.get(record["ref"])
        new = _placement_of(obj)
        if old is not None and not _same_placement(old, obj):
            moved[record["ref"]] = {"before": old, "after": new}
    return created, moved, status_code, before, grounded


@method("assembly.create")
def create_assembly(ctx, params):
    payload = params.get("payload") or params
    if not isinstance(payload, dict):
        _fail(INVALID_PARAMS, "assembly.create expects a compiled payload object.")
    name = str(payload.get("name") or "").strip()
    if not name:
        _fail(INVALID_PARAMS, "Assembly payload name is required.")
    backend = str(payload.get("backend") or "placement")
    if backend == "auto":
        backend = "placement"
    if backend not in ("placement", "native"):
        _fail(
            UNSUPPORTED,
            f"Assembly backend {backend!r} is not implemented; use placement or native.",
            suggestion="Use backend='placement' or backend='native' (fixed/plane offset=0).",
            retryable=False,
        )
    doc = _document(payload.get("document"))
    raw_parts = payload.get("parts") or []
    if not isinstance(raw_parts, list) or not raw_parts:
        _fail(INVALID_PARAMS, "Assembly payload must contain a non-empty parts[] array.")
    raw_joints = payload.get("joints") or []
    if not isinstance(raw_joints, list):
        _fail(INVALID_PARAMS, "Assembly payload joints[] must be an array.")
    native_joints = [dict(joint) for joint in raw_joints if isinstance(joint, dict)]
    joints = [_sanitize_joint(joint) for joint in native_joints]
    placements = payload.get("placements") or {}
    if not isinstance(placements, dict):
        _fail(INVALID_PARAMS, "Assembly payload placements must be an object keyed by parts[].ref.")
    refs = {str(part.get("ref")) for part in raw_parts if isinstance(part, dict)}
    for joint in joints:
        for side in ("a", "b"):
            value = joint.get(side) if isinstance(joint.get(side), dict) else {}
            part_ref = value.get("part")
            if part_ref not in refs:
                _fail(
                    CONFLICT,
                    f"Joint {joint.get('name')!r} references unknown part {part_ref!r}.",
                    suggestion="Ensure joints[].a/b use parts[].ref values from the compiled payload.",
                )

    existing = doc.getObject(name)
    if existing is not None and existing.TypeId != _ASSEMBLY_TYPE:
        _fail(
            CONFLICT,
            f"Object {name!r} already exists as {existing.TypeId}, not an assembly container.",
            suggestion="Choose another assembly name or rename the existing object.",
        )
    created: list[str] = []
    modified: set[str] = set()
    if existing is None:
        try:
            assembly = doc.addObject(_ASSEMBLY_TYPE, name)
        except Exception as exc:
            _fail(
                UNSUPPORTED,
                f"Could not create Assembly container {name!r}: {exc}",
                suggestion="Use FreeCAD 1.0 with the Assembly workbench available (see bridge_ping.assembly_available).",
            )
        try:
            assembly.Type = "Assembly"
        except Exception:
            pass
        _ensure_joint_group(assembly)
        created.append(assembly.Name)
    else:
        assembly = existing
        modified.add(assembly.Name)

    records, record_modified, record_warnings = _build_records(doc, assembly, raw_parts, placements)
    modified.update(record_modified)
    doc.recompute()
    if backend == "native":
        _clear_native_joint_objects(
            doc,
            _ensure_joint_group(assembly),
            [str(joint.get("name") or "") for joint in native_joints],
            include_grounds=True,
        )
        native_created, moved, status_code, _before, grounded = _native_build(
            doc, assembly, records, native_joints
        )
        created.extend(native_created)
        warnings = _dedupe(list(payload.get("warnings") or []) + record_warnings)
        if joints and not moved:
            warnings.append("NATIVE_NO_MOVEMENT")
        placements_out = _actual_placements(doc, records)
        _write_meta(assembly, records, joints, backend, warnings)
        doc.recompute()
        by_ref = {record["ref"]: record for record in records}
        for ref in moved:
            record = by_ref.get(ref)
            obj = doc.getObject(record.get("source")) if record else None
            if obj is not None:
                modified.add(obj.Name)
        solver = {
            "status": "solved" if status_code == 0 else "not_converged",
            "backend": "native",
            "iterations": 0,
        }
        native = {
            "grounded": grounded,
            "moved": moved,
            "solver_code": status_code,
        }
        if status_code != 0:
            _fail(
                OPERATION_FAILED,
                f"Native assembly solver returned status {status_code}.",
                suggestion="Check joint references; fall back to backend='placement' if needed.",
                solver=solver,
                native=native,
            )
        return {
            "ok": True,
            "assembly": _assembly_info(assembly),
            "document": _doc_info(doc),
            "parts": records,
            "joints": joints,
            "backend": backend,
            "placements": placements_out,
            "solver": solver,
            "native": native,
            "warnings": warnings,
            "objects_created": created,
            "objects_modified": sorted(modified),
        }

    verify = _verify_records(doc, records, placements)
    warnings = _dedupe(list(payload.get("warnings") or []) + record_warnings + verify)
    _write_meta(assembly, records, joints, backend, warnings)
    doc.recompute()
    placements_out = _actual_placements(doc, records)
    return {
        "ok": True,
        "assembly": _assembly_info(assembly),
        "document": _doc_info(doc),
        "parts": records,
        "joints": joints,
        "backend": backend,
        "placements": placements_out,
        "solver": _solver(backend, warnings),
        "warnings": warnings,
        "objects_created": created,
        "objects_modified": sorted(modified),
    }

@method("assembly.add_joint")
def add_joint(ctx, params):
    doc = _document(params.get("document"))
    assembly = _assembly_object(doc, str(params.get("assembly") or ""))
    raw_joint = params.get("joint") or {}
    if not isinstance(raw_joint, dict):
        _fail(INVALID_PARAMS, "joint must be a compiled joint object.")
    joint = _sanitize_joint(raw_joint)
    if not joint.get("name") or not joint.get("type"):
        _fail(INVALID_PARAMS, "joint.name and joint.type are required.")
    requested_backend = str(params.get("backend") or "")
    if requested_backend and requested_backend not in ("placement", "native"):
        _fail(
            UNSUPPORTED,
            f"Assembly backend {requested_backend!r} is not implemented; use placement or native.",
            suggestion="Use backend='placement' or backend='native'.",
            retryable=False,
        )
    parts_meta, joints_meta, stored_backend, stored_warnings = _read_meta(assembly)
    backend = requested_backend or stored_backend or "placement"
    placements = params.get("placements") or {}
    if not isinstance(placements, dict):
        _fail(INVALID_PARAMS, "placements must be an object keyed by parts[].ref.")
    incoming = params.get("parts") or []
    if not isinstance(incoming, list):
        _fail(INVALID_PARAMS, "parts must be an array.")
    records, modified, record_warnings = _merge_records(doc, assembly, parts_meta, incoming, placements)
    if not records:
        _fail(
            CONFLICT,
            f"Assembly {assembly.Name!r} has no recorded parts.",
            suggestion="Call assembly_create first, or pass parts[] together with placements.",
        )
    refs = {record.get("ref") for record in records}
    for side in ("a", "b"):
        value = joint.get(side) if isinstance(joint.get(side), dict) else {}
        if value.get("part") not in refs:
            _fail(
                CONFLICT,
                f"Joint {joint.get('name')!r} references unknown part {value.get('part')!r}.",
                suggestion="Add the part to the assembly spec or use an existing parts[].ref.",
            )
    joints = [item for item in joints_meta if item.get("name") != joint.get("name")]
    joints.append(joint)
    if backend == "native":
        _clear_native_joint_objects(
            doc, _ensure_joint_group(assembly), [str(joint.get("name") or "")]
        )
        native_created, moved, status_code, _before, grounded = _native_build(
            doc, assembly, records, [dict(raw_joint)], ground=False
        )
        warnings = _dedupe(
            list(params.get("warnings") or []) + stored_warnings + record_warnings
        )
        if not moved:
            warnings.append("NATIVE_NO_MOVEMENT")
        placements_out = _actual_placements(doc, records)
        _write_meta(assembly, records, joints, backend, warnings)
        doc.recompute()
        modified_names = set(modified)
        modified_names.add(assembly.Name)
        by_ref = {record["ref"]: record for record in records}
        for ref in moved:
            record = by_ref.get(ref)
            obj = doc.getObject(record.get("source")) if record else None
            if obj is not None:
                modified_names.add(obj.Name)
        solver = {
            "status": "solved" if status_code == 0 else "not_converged",
            "backend": "native",
            "iterations": 0,
        }
        native = {"grounded": grounded, "moved": moved, "solver_code": status_code}
        if status_code != 0:
            _fail(
                OPERATION_FAILED,
                f"Native assembly solver returned status {status_code}.",
                suggestion="Check joint references; fall back to backend='placement' if needed.",
                solver=solver,
                native=native,
            )
        return {
            "ok": True,
            "assembly": _assembly_info(assembly),
            "joint": joint,
            "parts": records,
            "backend": backend,
            "placements": placements_out,
            "solver": solver,
            "native": native,
            "warnings": warnings,
            "objects_created": native_created,
            "objects_modified": sorted(modified_names),
        }

    doc.recompute()
    verify = _verify_records(doc, records, placements)
    warnings = _dedupe(list(params.get("warnings") or []) + stored_warnings + record_warnings + verify)
    _write_meta(assembly, records, joints, backend, warnings)
    doc.recompute()
    placements_out = _actual_placements(doc, records)
    modified_names = set(modified)
    modified_names.add(assembly.Name)
    return {
        "ok": True,
        "assembly": _assembly_info(assembly),
        "joint": joint,
        "parts": records,
        "backend": backend,
        "placements": placements_out,
        "solver": _solver(backend, warnings),
        "warnings": warnings,
        "objects_created": [],
        "objects_modified": sorted(modified_names),
    }

@method("assembly.solve")
def solve_assembly(ctx, params):
    doc = _document(params.get("document"))
    assembly = _assembly_object(doc, str(params.get("assembly") or ""))
    parts_meta, _joints, backend, stored_warnings = _read_meta(assembly)
    if not parts_meta:
        _fail(
            CONFLICT,
            f"Assembly {assembly.Name!r} has no stored placement solution.",
            suggestion="Call assembly_create (or assembly_add_joint) before assembly_solve.",
        )
    previous = _actual_placements(doc, [dict(record) for record in parts_meta])
    if backend == "native":
        status_code = int(assembly.solve())
        doc.recompute()
        placements_out = _actual_placements(doc, parts_meta)
        modified_native: set[str] = set()
        by_ref = {record["ref"]: record for record in parts_meta}
        for ref, old in previous.items():
            record = by_ref.get(ref)
            obj = doc.getObject(record.get("source")) if record else None
            if obj is None:
                continue
            if old is not None and not _same_placement(old, obj):
                modified_native.add(obj.Name)
        warnings = _dedupe(list(stored_warnings))
        solver = {
            "status": "solved" if status_code == 0 else "not_converged",
            "backend": "native",
            "iterations": 0,
        }
        result = {
            "ok": True,
            "assembly": _assembly_info(assembly),
            "backend": backend,
            "placements": placements_out,
            "solver": solver,
            "native": {"solver_code": status_code},
            "warnings": warnings,
            "objects_created": [],
            "objects_modified": sorted(modified_native),
        }
        if params.get("store_prev"):
            result["previous"] = previous
        if status_code != 0:
            _fail(
                OPERATION_FAILED,
                f"Native assembly solver returned status {status_code}.",
                suggestion="Check joint references; fall back to backend='placement' if needed.",
                solver=solver,
                native=result["native"],
            )
        return result

    expected = {
        record["ref"]: record.get("placement")
        for record in parts_meta
        if record.get("placement") is not None
    }
    modified: set[str] = set()
    for record in parts_meta:
        raw = record.get("placement")
        obj = doc.getObject(record.get("source"))
        if raw is None or obj is None:
            continue
        before = _placement_of(obj)
        _apply_placement(obj, raw)
        after = _placement_of(obj)
        if before != after:
            modified.add(obj.Name)
        record["placement"] = after
    doc.recompute()
    verify = _verify_records(doc, parts_meta, expected)
    base_warnings = [
        warning
        for warning in stored_warnings
        if not warning.startswith(("PLACEMENT_MISMATCH", "PART_MISSING"))
    ]
    warnings = _dedupe(base_warnings + verify)
    placements_out = _actual_placements(doc, parts_meta)
    result = {
        "ok": True,
        "assembly": _assembly_info(assembly),
        "backend": backend,
        "placements": placements_out,
        "solver": _solver(backend, warnings),
        "warnings": warnings,
        "objects_created": [],
        "objects_modified": sorted(modified),
    }
    if params.get("store_prev"):
        result["previous"] = previous
    return result


@method("assembly.inspect")
def inspect_assembly(ctx, params):
    doc = _document(params.get("document"))
    assembly = _assembly_object(doc, str(params.get("assembly") or ""))
    parts_meta, joints, backend, stored_warnings = _read_meta(assembly)
    warnings = list(stored_warnings)
    if not parts_meta:
        warnings.append("ASSEMBLY_METADATA_MISSING")
        for obj in _group_parts(assembly):
            parts_meta.append(_new_record(obj, obj.Name, False))
    parts_out: list[dict] = []
    for record in parts_meta:
        obj = doc.getObject(record.get("source"))
        if obj is None:
            warnings.append(f"PART_MISSING:{record.get('ref')}")
            placement = record.get("placement")
        else:
            placement = _placement_of(obj)
        parts_out.append(
            {
                "ref": record.get("ref"),
                "source": record.get("source"),
                "label": record.get("label"),
                "grounded": bool(record.get("grounded")),
                "placement": placement,
            }
        )
    expected = {
        record["ref"]: record.get("placement")
        for record in parts_meta
        if record.get("placement") is not None
    }
    verify = _verify_records(doc, parts_meta, expected) if parts_meta else []
    base_warnings = [
        warning
        for warning in warnings
        if not warning.startswith(("PLACEMENT_MISMATCH", "PART_MISSING"))
    ]
    warnings = _dedupe(base_warnings + verify)
    return {
        "ok": True,
        "assembly": _assembly_info(assembly),
        "parts": parts_out,
        "joints": joints,
        "backend": backend,
        "solver": _solver(backend, warnings),
        "warnings": warnings,
        "objects_created": [],
        "objects_modified": [],
    }


@method("assembly.list")
def list_assemblies(ctx, params):
    doc = _document(params.get("document"))
    assemblies: list[dict[str, Any]] = []
    for obj in doc.Objects:
        if obj.TypeId != _ASSEMBLY_TYPE:
            continue
        parts_meta, joints, backend, _warnings = _read_meta(obj)
        if not parts_meta:
            parts_meta = [_new_record(child, child.Name, False) for child in _group_parts(obj)]
        assemblies.append(
            {
                "name": obj.Name,
                "label": obj.Label,
                "type": obj.TypeId,
                "parts": [record.get("ref") for record in parts_meta],
                "joints": [joint.get("name") for joint in joints],
                "backend": backend,
            }
        )
    return {
        "ok": True,
        "document": _doc_info(doc),
        "assemblies": assemblies,
        "warnings": [],
        "objects_created": [],
        "objects_modified": [],
    }

