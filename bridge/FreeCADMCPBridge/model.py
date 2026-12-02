"""Phase 2 model.* operations: model.create, model.inspect, model.list.

The MCP server compiles a FeatureSpec into a payload (validated, feasibility-checked,
selectors resolved semantically). This module only *executes* that payload with
PartDesign objects, then validates the resulting B-Rep.
"""
from __future__ import annotations

import json

import FreeCAD  # type: ignore
import Part  # type: ignore
import Sketcher  # type: ignore

App = FreeCAD  # FreeCAD exposes Vector/Rotation/Placement through the App alias

from .inspect_utils import build_tree, object_summary, parameters, shape_summary
from .protocol import CONFLICT, INVALID_PARAMS, NOT_FOUND, OPERATION_FAILED, UNSUPPORTED, ProtocolError
from .registry import method

_PLANES = ("XY", "XZ", "YZ")


# --------------------------------------------------------------------------- helpers
def _unique_name(doc, base: str) -> str:
    name = base or "Object"
    index = 1
    while doc.getObject(name) is not None:
        index += 1
        name = f"{base}{index:03d}"
    return name


def _origin_plane(body, plane: str):
    origin = getattr(body, "Origin", None)
    features = list(getattr(origin, "OriginFeatures", []) or []) if origin is not None else []
    for feature in features:
        if str(getattr(feature, "Role", "") or "") == f"{plane}_Plane":
            return feature
    for feature in features:
        name = str(getattr(feature, "Name", "") or "")
        if name.upper().startswith(plane.upper()):
            return feature
    return None


def _add_curve(sketch, curve) -> int:
    before = int(sketch.GeometryCount)
    sketch.addGeometry(curve, False)
    if int(sketch.GeometryCount) != before + 1:
        raise ProtocolError(OPERATION_FAILED, "Sketcher rejected a geometry primitive")
    return before


def _add_geometry(sketch, geometry) -> None:
    loop_indices: dict[int, list[int]] = {}
    for item in geometry:
        kind = item.get("kind")
        if kind == "circle":
            center = item.get("center") or [0.0, 0.0]
            curve = Part.Circle(
                App.Vector(float(center[0]), float(center[1]), 0.0),
                App.Vector(0.0, 0.0, 1.0),
                float(item["radius"]),
            )
            _add_curve(sketch, curve)
        elif kind == "rectangle":
            center = item.get("center") or [0.0, 0.0]
            cx, cy = float(center[0]), float(center[1])
            half_w = float(item["width"]) / 2.0
            half_h = float(item["height"]) / 2.0
            corners = [
                (cx - half_w, cy - half_h),
                (cx + half_w, cy - half_h),
                (cx + half_w, cy + half_h),
                (cx - half_w, cy + half_h),
            ]
            indices = []
            for index in range(4):
                start = corners[index]
                end = corners[(index + 1) % 4]
                segment = Part.LineSegment(
                    App.Vector(start[0], start[1], 0.0), App.Vector(end[0], end[1], 0.0)
                )
                indices.append(_add_curve(sketch, segment))
            for index in range(4):
                sketch.addConstraint(
                    Sketcher.Constraint("Coincident", indices[index], 2, indices[(index + 1) % 4], 1)
                )
        elif kind == "line":
            segment = Part.LineSegment(
                App.Vector(float(item["start"][0]), float(item["start"][1]), 0.0),
                App.Vector(float(item["end"][0]), float(item["end"][1]), 0.0),
            )
            index = _add_curve(sketch, segment)
            loop_indices.setdefault(int(item.get("loop", 0)), []).append(index)
        elif kind == "arc":
            curve = Part.ArcOfCircle(
                App.Vector(float(item["start"][0]), float(item["start"][1]), 0.0),
                App.Vector(float(item["mid"][0]), float(item["mid"][1]), 0.0),
                App.Vector(float(item["end"][0]), float(item["end"][1]), 0.0),
            )
            index = _add_curve(sketch, curve)
            loop_indices.setdefault(int(item.get("loop", 0)), []).append(index)
        else:
            raise ProtocolError(UNSUPPORTED, f"Unsupported sketch primitive: {kind}")

    # Line/arc groups need explicit coincident constraints to form closed wires.
    for indices in loop_indices.values():
        if len(indices) < 2:
            continue
        for index in range(len(indices)):
            sketch.addConstraint(
                Sketcher.Constraint("Coincident", indices[index], 2, indices[(index + 1) % len(indices)], 1)
            )


def _add_sketch(doc, body, spec: dict):
    plane = str(spec.get("plane") or "XY").upper()
    if plane not in _PLANES:
        raise ProtocolError(UNSUPPORTED, f"Unsupported sketch plane: {plane}")
    sketch = doc.addObject("Sketcher::SketchObject", _unique_name(doc, str(spec["name"])))
    body.addObject(sketch)
    plane_object = _origin_plane(body, plane)
    if plane_object is None:
        raise ProtocolError(
            UNSUPPORTED,
            f"Body origin plane {plane}_Plane is not available; cannot attach sketch {sketch.Name}.",
        )
    sketch.AttachmentSupport = [(plane_object, "")]
    sketch.MapMode = "FlatFace"
    offset = float(spec.get("offset") or 0.0)
    normal = {"XY": (0.0, 0.0, 1.0), "XZ": (0.0, 1.0, 0.0), "YZ": (1.0, 0.0, 0.0)}[plane]
    sketch.AttachmentOffset = FreeCAD.Placement(
        FreeCAD.Vector(normal[0] * offset, normal[1] * offset, normal[2] * offset),
        FreeCAD.Rotation(),
    )
    _add_geometry(sketch, spec.get("geometry") or [])
    return sketch


def _add_pad(doc, body, sketch, operation: dict):
    pad = doc.addObject("PartDesign::Pad", _unique_name(doc, f"{sketch.Name}_Pad"))
    body.addObject(pad)
    pad.Profile = sketch
    pad.Type = "Length"
    pad.Length = float(operation["length"])
    pad.Midplane = bool(operation.get("symmetric", False))
    pad.Reversed = bool(operation.get("reverse", False))
    return pad


def _add_pocket(doc, body, sketch, operation: dict):
    pocket = doc.addObject("PartDesign::Pocket", _unique_name(doc, f"{sketch.Name}_Pocket"))
    body.addObject(pocket)
    pocket.Profile = sketch
    if bool(operation.get("through_all", False)):
        pocket.Type = "ThroughAll"
        pocket.Midplane = True
    else:
        pocket.Type = "Length"
        pocket.Length = float(operation["depth"])
        pocket.Midplane = bool(operation.get("symmetric", False))
    pocket.Reversed = bool(operation.get("reverse", False))
    return pocket


def _add_revolution(doc, body, sketch, operation: dict):
    revolution = doc.addObject(
        "PartDesign::Revolution", _unique_name(doc, f"{sketch.Name}_Revolution")
    )
    body.addObject(revolution)
    revolution.Profile = sketch
    revolution.ReferenceAxis = (sketch, [str(operation.get("axis") or "V_Axis")])
    revolution.Angle = float(operation.get("angle", 360.0))
    revolution.Midplane = bool(operation.get("midplane", False))
    revolution.Reversed = bool(operation.get("reversed", False))
    return revolution


def _add_loft(doc, body, sketches: dict, operation: dict):
    loft = doc.addObject("PartDesign::AdditiveLoft", _unique_name(doc, "Loft"))
    body.addObject(loft)
    loft.Profile = sketches[operation["profile"]]
    loft.Sections = [sketches[name] for name in operation["sections"]]
    loft.Ruled = bool(operation.get("ruled", False))
    loft.Closed = bool(operation.get("closed", False))
    loft.Midplane = bool(operation.get("midplane", False))
    return loft


def _is_vertical(edge) -> bool:
    try:
        curve = edge.Curve
        if type(curve).__name__ == "Line":
            direction = curve.Direction
            return abs(direction.z) > 0.999 and abs(direction.x) < 1e-6 and abs(direction.y) < 1e-6
    except Exception:
        pass
    try:
        points = [vertex.Point for vertex in edge.Vertexes]
        if len(points) < 2:
            return False
        first, last = points[0], points[-1]
        return (
            abs(first.x - last.x) < 1e-6
            and abs(first.y - last.y) < 1e-6
            and abs(first.z - last.z) > 1e-6
        )
    except Exception:
        return False


def _edge_center(edge):
    try:
        return edge.CenterOfMass
    except Exception:
        return None


def _select_edges(shape, selector: str, profile_box) -> list[str]:
    """Resolve an edge selector against the current tip shape."""
    names: list[str] = []
    for index, edge in enumerate(shape.Edges, start=1):
        if not _is_vertical(edge):
            continue
        if selector == "all_vertical_edges_of_hole":
            center = _edge_center(edge)
            if center is None or profile_box is None:
                continue
            if not (
                profile_box[0] + 1e-6 < center.x < profile_box[1] - 1e-6
                and profile_box[2] + 1e-6 < center.y < profile_box[3] - 1e-6
            ):
                continue
        elif selector != "all_vertical_edges":
            raise ProtocolError(UNSUPPORTED, f"Unsupported edge selector: {selector}")
        names.append(f"Edge{index}")
    return names


def _add_dressup(doc, body, tip, operation: dict, edge_names: list[str]):
    kind = operation["op"]
    type_id = "PartDesign::Fillet" if kind == "fillet" else "PartDesign::Chamfer"
    obj = doc.addObject(type_id, _unique_name(doc, f"{tip.Name}_{kind.title()}"))
    body.addObject(obj)
    obj.Base = (tip, edge_names)
    if kind == "fillet":
        obj.Radius = float(operation["radius"])
    else:
        obj.Size = float(operation["size"])
    return obj


def _profile_box(payload: dict):
    """Bounding box (xmin, xmax, ymin, ymax) of the base pad sketch geometry."""
    first_pad = next((op for op in payload.get("operations", []) if op.get("op") == "pad"), None)
    if first_pad is None:
        return None
    sketch = next((item for item in payload.get("sketches", []) if item["name"] == first_pad["sketch"]), None)
    if sketch is None:
        return None
    boxes = []
    for item in sketch.get("geometry", []):
        center = item.get("center") or [0.0, 0.0]
        cx, cy = float(center[0]), float(center[1])
        if item.get("kind") == "circle":
            radius = float(item["radius"])
            boxes.append((cx - radius, cx + radius, cy - radius, cy + radius))
        elif item.get("kind") == "rectangle":
            half_w = float(item["width"]) / 2.0
            half_h = float(item["height"]) / 2.0
            boxes.append((cx - half_w, cx + half_w, cy - half_h, cy + half_h))
        elif item.get("kind") == "line":
            start, end = item["start"], item["end"]
            boxes.append(
                (
                    min(float(start[0]), float(end[0])),
                    max(float(start[0]), float(end[0])),
                    min(float(start[1]), float(end[1])),
                    max(float(start[1]), float(end[1])),
                )
            )
        elif item.get("kind") == "arc":
            points = [item["start"], item["mid"], item["end"]]
            boxes.append(
                (
                    min(float(point[0]) for point in points),
                    max(float(point[0]) for point in points),
                    min(float(point[1]) for point in points),
                    max(float(point[1]) for point in points),
                )
            )
    if not boxes:
        return None
    return (
        min(box[0] for box in boxes),
        max(box[1] for box in boxes),
        min(box[2] for box in boxes),
        max(box[3] for box in boxes),
    )


def _document(name=None, create_name=None):
    if name:
        doc = FreeCAD.getDocument(name)
        if doc is None:
            raise ProtocolError(NOT_FOUND, f"Document not found: {name}")
        return doc, False
    doc = FreeCAD.ActiveDocument
    if doc is not None:
        return doc, False
    return FreeCAD.newDocument(create_name or "Model"), True


_ROLES = {
    "PartDesign::Body": "body",
    "Sketcher::SketchObject": "sketch",
    "PartDesign::Pad": "pad",
    "PartDesign::Pocket": "pocket",
    "PartDesign::Fillet": "fillet",
    "PartDesign::Chamfer": "chamfer",
}


def _role(obj) -> str:
    return _ROLES.get(obj.TypeId, "feature")


def _is_helper(obj) -> bool:
    type_id = obj.TypeId
    return type_id.startswith("App::Origin") or type_id in ("App::Line", "App::Plane", "App::Point")


def _belongs_to(obj, root) -> bool:
    try:
        parent = obj.getParentGroup()
        if parent is not None and parent.Name == root.Name:
            return True
    except Exception:
        pass
    try:
        return any(item.Name == root.Name for item in (getattr(obj, "InList", None) or []))
    except Exception:
        return False


def _model_objects(doc, root):
    if root is None:
        return []
    candidates = []
    try:
        candidates.extend(list(getattr(root, "Group", []) or []))
    except Exception:
        pass
    seen = {obj.Name for obj in candidates}
    for obj in doc.Objects:
        if obj.Name in seen or obj is root:
            continue
        if _belongs_to(obj, root):
            candidates.append(obj)
            seen.add(obj.Name)
    if root not in candidates:
        candidates.insert(0, root)
    seen = set()
    result = []
    for obj in candidates:
        if obj.Name in seen or _is_helper(obj):
            continue
        seen.add(obj.Name)
        result.append(obj)
    return result


def _selectors_for(doc, root, shape) -> list[str]:
    sketches: list[str] = []
    holes: set[str] = set()
    for obj in _model_objects(doc, root):
        if obj.TypeId == "Sketcher::SketchObject":
            sketches.append(obj.Name)
        elif obj.TypeId == "PartDesign::Pocket":
            profile = getattr(obj, "Profile", None)
            if isinstance(profile, tuple):  # PropertyLinkSub reads back as (object, subelements)
                profile = profile[0] if profile else None
            name = getattr(profile, "Name", None)
            if name:
                holes.add(name)
    selectors = [f"sketch:{name}" for name in sketches]
    try:
        has_faces = shape is not None and not shape.isNull() and len(shape.Faces) > 0
    except Exception:
        has_faces = False
    if has_faces:
        selectors.extend(["topmost_planar_face", "bottom_planar_face", "face:normal=+Z,largest"])
        selectors.append("all_vertical_edges")
    selectors.extend(f"hole:{name}:inner_cylindrical" for name in sorted(holes))
    if holes:
        selectors.append("all_vertical_edges_of_hole")
    return selectors


def _find_model(doc, name):
    if name:
        obj = doc.getObject(name)
        if obj is None:
            raise ProtocolError(NOT_FOUND, f"Object not found: {name}")
        return obj
    for obj in doc.Objects:
        if obj.TypeId == "PartDesign::Body":
            return obj
    for obj in doc.Objects:
        shape = getattr(obj, "Shape", None)
        if shape is not None and not shape.isNull():
            return obj
    raise ProtocolError(NOT_FOUND, f"Document {doc.Name} has no model object yet; call model_create first.")


def _write_feature_spec(body, spec) -> None:
    if not isinstance(spec, dict):
        return
    try:
        if "MCPFeatureSpec" not in list(getattr(body, "PropertiesList", []) or []):
            body.addProperty("App::PropertyString", "MCPFeatureSpec", "MCP", "Stored FeatureSpec (JSON)")
        body.MCPFeatureSpec = json.dumps(spec, ensure_ascii=False)
    except Exception:
        pass


def _read_feature_spec(body):
    try:
        raw = getattr(body, "MCPFeatureSpec", None)
        if not raw:
            return None
        value = json.loads(raw)
        return value if isinstance(value, dict) else None
    except Exception:
        return None


def _remove_body_features(doc, body) -> list[str]:
    """Remove Body children in dependency order (leaves first), keeping Origin."""
    candidates = [obj for obj in _model_objects(doc, body) if obj is not body]
    remaining = list(candidates)
    removed: list[str] = []
    while remaining:
        leaf = next(
            (
                obj
                for obj in remaining
                if not any(dependent in remaining for dependent in (getattr(obj, "InList", None) or []))
            ),
            None,
        )
        if leaf is None:
            leaf = remaining[-1]
        name = leaf.Name
        try:
            doc.removeObject(name)
        except Exception as exc:
            raise ProtocolError(
                OPERATION_FAILED,
                f"Could not remove feature {name} from {body.Name}: {exc}",
                {"body": body.Name, "removed": removed},
            ) from exc
        removed.append(name)
        remaining.remove(leaf)
    try:
        body.Tip = None
    except Exception:
        pass
    doc.recompute()
    return removed


def _build_features(doc, body, payload: dict):
    """Create sketches/features on a Body and return (sketches, features, tip, created)."""
    created: list[str] = []
    sketches: dict[str, object] = {}
    for sketch_spec in payload.get("sketches") or []:
        sketch = _add_sketch(doc, body, sketch_spec)
        sketches[str(sketch_spec["name"])] = sketch
        created.append(sketch.Name)

    profile_box = _profile_box(payload)
    tip = None
    features: list[str] = []
    for operation in payload.get("operations") or []:
        op = operation["op"]
        if op == "pad":
            tip = _add_pad(doc, body, sketches[operation["sketch"]], operation)
        elif op == "pocket":
            tip = _add_pocket(doc, body, sketches[operation["sketch"]], operation)
        elif op == "revolve":
            tip = _add_revolution(doc, body, sketches[operation["sketch"]], operation)
        elif op == "loft":
            tip = _add_loft(doc, body, sketches, operation)
        elif op in {"fillet", "chamfer"}:
            if tip is None:
                raise ProtocolError(OPERATION_FAILED, f"{op} requires a preceding pad or pocket")
            doc.recompute()
            shape = getattr(tip, "Shape", None)
            edge_names = _select_edges(shape, operation["edges"], profile_box) if shape is not None else []
            if not edge_names:
                raise ProtocolError(
                    OPERATION_FAILED,
                    f"Edge selector '{operation['edges']}' matched no edge on {tip.Name}.",
                    {
                        "selector": operation["edges"],
                        "available_selectors": ["all_vertical_edges", "all_vertical_edges_of_hole"],
                    },
                )
            tip = _add_dressup(doc, body, tip, operation, edge_names)
        else:
            raise ProtocolError(UNSUPPORTED, f"Unsupported operation: {op}")
        features.append(tip.Name)
        created.append(tip.Name)

    try:
        if tip is not None:
            body.Tip = tip
    except Exception:
        pass
    doc.recompute()
    return sketches, features, tip, created


def _resolve_boolean_source(doc, name: str):
    obj = doc.getObject(str(name))
    if obj is None:
        matches = [item for item in doc.Objects if str(item.Label) == str(name)]
        if len(matches) == 1:
            obj = matches[0]
    if obj is None:
        raise ProtocolError(
            NOT_FOUND,
            f"Boolean source {name!r} was not found in document {doc.Name!r}.",
            {"available": sorted(item.Name for item in doc.Objects)[:30]},
        )
    shape = getattr(obj, "Shape", None)
    if shape is None or shape.isNull():
        raise ProtocolError(
            OPERATION_FAILED,
            f"Boolean source {obj.Name!r} has no valid shape.",
            {"source": obj.Name, "type": obj.TypeId},
        )
    return obj


def _create_boolean(doc, payload: dict, name: str, document_created: bool):
    operations = payload.get("operations") or []
    if not operations:
        raise ProtocolError(INVALID_PARAMS, "boolean payload must contain at least one operation.")
    created: list[str] = []
    if document_created:
        created.append(f"document:{doc.Name}")
    features: list[str] = []
    result = None
    for index, operation in enumerate(operations):
        op = str(operation.get("op") or "")
        result_name = str(operation.get("name") or (name if index == 0 else f"{name}_{index + 1}"))
        if doc.getObject(result_name) is not None:
            raise ProtocolError(
                CONFLICT,
                f"Boolean result name {result_name!r} already exists.",
                suggestion="Use a unique operation name or a different FeatureSpec name.",
                details={"name": result_name, "operation": op},
            )
        if op in {"fuse", "common"}:
            objects = [_resolve_boolean_source(doc, item) for item in operation.get("objects") or []]
            if len(objects) < 2:
                raise ProtocolError(INVALID_PARAMS, f"boolean {op} requires at least two objects.")
            type_id = "Part::MultiFuse" if op == "fuse" else "Part::MultiCommon"
            result = doc.addObject(type_id, result_name)
            result.Shapes = objects
            doc.recompute()
            created.append(result.Name)
        elif op == "cut":
            base = _resolve_boolean_source(doc, operation.get("base"))
            tools = [_resolve_boolean_source(doc, item) for item in operation.get("tools") or []]
            if not tools:
                raise ProtocolError(INVALID_PARAMS, "boolean cut requires at least one tool.")
            current = base
            for tool_index, tool in enumerate(tools):
                cut_name = (
                    result_name
                    if tool_index == len(tools) - 1
                    else f"{result_name}_step{tool_index + 1}"
                )
                if doc.getObject(cut_name) is not None:
                    raise ProtocolError(
                        CONFLICT,
                        f"Boolean intermediate name {cut_name!r} already exists.",
                        suggestion="Use a unique operation name or remove the stale object.",
                    )
                cut = doc.addObject("Part::Cut", cut_name)
                cut.Base = current
                cut.Tool = tool
                doc.recompute()
                created.append(cut.Name)
                current = cut
            result = current
        else:
            raise ProtocolError(INVALID_PARAMS, f"Unsupported boolean operation {op!r}.")
        features.append(result.Name)

    shape = getattr(result, "Shape", None)
    summary = shape_summary(shape)
    if not summary.get("valid"):
        raise ProtocolError(
            OPERATION_FAILED,
            f"The boolean result {result.Name} is not a valid B-Rep.",
            {"document": doc.Name, "object": result.Name, "shape": summary, "objects_created": created},
        )
    _write_feature_spec(result, payload.get("spec"))
    return {
        "ok": True,
        "document": {
            "name": doc.Name,
            "label": doc.Label,
            "created": document_created,
            "active": (FreeCAD.ActiveDocument.Name if FreeCAD.ActiveDocument else None),
        },
        "object": {
            "name": result.Name,
            "label": result.Label,
            "type": result.TypeId,
            "tip": None,
        },
        "shape": summary,
        "valid": True,
        "sketches": [],
        "features": features,
        "selectors": _selectors_for(doc, result, shape),
        "warnings": [],
        "reused": False,
        "removed": [],
        "objects_created": created,
        "objects_modified": [],
    }


@method("model.create")
def create_model(ctx, params):
    payload = params.get("payload") or params
    name = str(payload.get("name") or "Model")
    doc, document_created = _document(payload.get("document"), name)

    spec_type = str(payload.get("type") or "prismatic")
    if spec_type == "boolean":
        if bool(payload.get("reuse")):
            raise ProtocolError(
                UNSUPPORTED,
                "reuse=true is not supported for boolean results.",
                {"suggestion": "Call model_create with a new boolean name instead."},
            )
        return _create_boolean(doc, payload, name, document_created)
    if spec_type not in {"prismatic", "revolved", "lofted"}:
        raise ProtocolError(UNSUPPORTED, f"Unsupported FeatureSpec type {spec_type!r}.")

    created: list[str] = []
    warnings: list[str] = []
    if document_created:
        created.append(f"document:{doc.Name}")

    existing = doc.getObject(name)
    removed: list[str] = []
    modified: list[str] = []
    reused = False
    if bool(payload.get("reuse")) and existing is not None:
        if existing.TypeId != "PartDesign::Body":
            raise ProtocolError(
                CONFLICT,
                f"Reuse target {name!r} is a {existing.TypeId}, not a PartDesign::Body.",
                {"object": name, "type": existing.TypeId},
            )
        body = existing
        removed = _remove_body_features(doc, body)
        modified = [body.Name]
        reused = True
    else:
        body = doc.addObject("PartDesign::Body", _unique_name(doc, name))
        created.append(body.Name)
        # A Body creates its Origin (and the XY/XZ/YZ planes) on first execute; the sketches
        # below attach to those plane objects, so recompute right away.
        doc.recompute()
        if _origin_plane(body, "XY") is None:
            doc.recompute()
        if bool(payload.get("reuse")) and existing is None:
            warnings.append("REUSE_TARGET_MISSING")

    sketches, features, tip, feature_created = _build_features(doc, body, payload)
    created.extend(feature_created)

    shape = getattr(tip, "Shape", None) if tip is not None else getattr(body, "Shape", None)
    summary = shape_summary(shape)
    if not summary.get("valid"):
        raise ProtocolError(
            OPERATION_FAILED,
            f"The compiled part {body.Name} is not a valid B-Rep.",
            {"document": doc.Name, "object": body.Name, "shape": summary, "objects_created": created},
        )
    _write_feature_spec(body, payload.get("spec"))

    return {
        "ok": True,
        "document": {
            "name": doc.Name,
            "label": doc.Label,
            "created": document_created,
            "active": (FreeCAD.ActiveDocument.Name if FreeCAD.ActiveDocument else None),
        },
        "object": {
            "name": body.Name,
            "label": body.Label,
            "type": body.TypeId,
            "tip": tip.Name if tip is not None else None,
        },
        "shape": summary,
        "valid": True,
        "sketches": [sketch.Name for sketch in sketches.values()],
        "features": features,
        "selectors": _selectors_for(doc, body, shape),
        "warnings": warnings,
        "reused": reused,
        "removed": removed,
        "objects_created": created,
        "objects_modified": modified,
    }


@method("model.spec")
def get_model_spec(ctx, params):
    doc, _created = _document(params.get("document"))
    target = _find_model(doc, params.get("object"))
    spec = _read_feature_spec(target)
    if spec is None:
        raise ProtocolError(
            NOT_FOUND,
            f"No stored FeatureSpec was found on {target.Name}.",
            suggestion="Recreate the Body with model_create so it stores its FeatureSpec.",
        )
    return {
        "ok": True,
        "document": {
            "name": doc.Name,
            "label": doc.Label,
            "active": (FreeCAD.ActiveDocument.Name if FreeCAD.ActiveDocument else None),
            "object_count": len(doc.Objects),
        },
        "object": {"name": target.Name, "label": target.Label, "type": target.TypeId},
        "spec": spec,
        "warnings": [],
        "objects_created": [],
        "objects_modified": [],
    }


@method("model.modify")
def modify_model(ctx, params):
    payload = params.get("payload") or params
    name = str(params.get("object") or payload.get("object") or "").strip()
    if not name:
        raise ProtocolError(NOT_FOUND, "model.modify requires an object Name.")
    doc, _created = _document(payload.get("document"))
    body = doc.getObject(name)
    if body is None:
        raise ProtocolError(NOT_FOUND, f"Object not found: {name}")
    if body.TypeId != "PartDesign::Body":
        raise ProtocolError(
            CONFLICT,
            f"Object {name!r} is a {body.TypeId}, not a PartDesign::Body.",
            {"object": name, "type": body.TypeId},
        )
    removed = _remove_body_features(doc, body)

    sketches, features, tip, created = _build_features(doc, body, payload)
    shape = getattr(tip, "Shape", None) if tip is not None else getattr(body, "Shape", None)
    summary = shape_summary(shape)
    if not summary.get("valid"):
        raise ProtocolError(
            OPERATION_FAILED,
            f"The modified part {body.Name} is not a valid B-Rep.",
            {"document": doc.Name, "object": body.Name, "shape": summary, "objects_created": created},
        )
    _write_feature_spec(body, payload.get("spec"))
    return {
        "ok": True,
        "document": {
            "name": doc.Name,
            "label": doc.Label,
            "active": (FreeCAD.ActiveDocument.Name if FreeCAD.ActiveDocument else None),
            "object_count": len(doc.Objects),
        },
        "object": {
            "name": body.Name,
            "label": body.Label,
            "type": body.TypeId,
            "tip": tip.Name if tip is not None else None,
        },
        "shape": summary,
        "valid": True,
        "sketches": [sketch.Name for sketch in sketches.values()],
        "features": features,
        "selectors": _selectors_for(doc, body, shape),
        "warnings": [],
        "reused": True,
        "removed": removed,
        "objects_created": created,
        "objects_modified": [body.Name],
    }


@method("model.inspect")
def inspect_model(ctx, params):
    doc, _created = _document(params.get("document"))
    include_shape = bool(params.get("include_shape", True))
    target = _find_model(doc, params.get("object"))
    shape = getattr(target, "Shape", None)

    model: dict = {
        "name": target.Name,
        "label": target.Label,
        "type": target.TypeId,
        "role": _role(target),
    }
    if include_shape:
        model["shape"] = shape_summary(shape)
    else:
        try:
            model["has_shape"] = shape is not None and not shape.isNull()
        except Exception:
            model["has_shape"] = False
    model["features"] = [
        {
            "name": obj.Name,
            "label": obj.Label,
            "type": obj.TypeId,
            "role": _role(obj),
            "parameters": parameters(obj),
        }
        for obj in _model_objects(doc, target)
        if obj is not target
    ]
    model["selectors"] = _selectors_for(doc, target, shape)
    feature_spec = _read_feature_spec(target)
    if feature_spec is not None:
        model["feature_spec"] = feature_spec

    warnings: list[str] = []
    if include_shape and not (model.get("shape") or {}).get("valid"):
        warnings.append(f"invalid_shape:{target.Name}")

    return {
        "ok": True,
        "document": {
            "name": doc.Name,
            "label": doc.Label,
            "active": (FreeCAD.ActiveDocument.Name if FreeCAD.ActiveDocument else None),
            "object_count": len(doc.Objects),
        },
        "model": model,
        "warnings": warnings,
        "objects_created": [],
        "objects_modified": [],
    }


@method("model.list")
def list_models(ctx, params):
    doc, _created = _document(params.get("document"))
    include_shape = bool(params.get("include_shape", False))
    objects = []
    for obj in doc.Objects:
        item = object_summary(obj, include_shape)
        item["role"] = _role(obj)
        objects.append(item)
    active = FreeCAD.ActiveDocument.Name if FreeCAD.ActiveDocument else None
    return {
        "ok": True,
        "document": {
            "name": doc.Name,
            "label": doc.Label,
            "active": doc.Name == active,
            "object_count": len(doc.Objects),
        },
        "objects": objects,
        "tree": build_tree(doc, objects),
        "active": active,
        "objects_created": [],
        "objects_modified": [],
    }
