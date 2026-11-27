"""Sketch creation and geometry operations."""
from __future__ import annotations

import math

import FreeCAD  # type: ignore
import Part  # type: ignore
import Sketcher  # type: ignore

from ..protocol import INVALID_PARAMS, OPERATION_FAILED, ProtocolError
from .helpers import mutating
from .registry import method
from .sketch_common import get_body, get_plane, get_sketch, point3, sketch_summary, solve


def _positive(spec: dict, key: str) -> float:
    try:
        value = float(spec[key])
    except (KeyError, TypeError, ValueError) as exc:
        raise ProtocolError(INVALID_PARAMS, f"{key} must be a positive number") from exc
    if value <= 0:
        raise ProtocolError(INVALID_PARAMS, f"{key} must be greater than zero")
    return value


@method("sketch.create")
@mutating()
def create(ctx, params):
    doc = ctx.active_document(params.get("document"))
    body = get_body(doc, params.get("body"))
    doc.recompute()
    sketch = body.newObject("Sketcher::SketchObject", params.get("name") or "Sketch")
    if params.get("label"):
        sketch.Label = str(params["label"])
    plane = get_plane(body, params.get("plane"))
    sketch.AttachmentSupport = [(plane, "")]
    sketch.MapMode = "FlatFace"
    offset = float(params.get("offset", 0.0))
    if offset:
        sketch.AttachmentOffset = FreeCAD.Placement(FreeCAD.Vector(0, 0, offset), FreeCAD.Rotation())
    doc.recompute()
    return {"body": body.Name, "sketch": sketch_summary(sketch), "solve": solve(sketch)}


@method("sketch.add_geometry")
@mutating()
def add_geometry(ctx, params):
    doc, sketch = get_sketch(ctx, params)
    specs = params.get("geometry")
    if not isinstance(specs, list) or not specs:
        raise ProtocolError(INVALID_PARAMS, "geometry must be a non-empty list")
    added = []
    for index, spec in enumerate(specs):
        if not isinstance(spec, dict):
            raise ProtocolError(INVALID_PARAMS, f"geometry[{index}] must be an object")
        kind = str(spec.get("type", "")).lower()
        try:
            if kind == "line":
                gid = sketch.addGeometry(
                    Part.LineSegment(point3(spec.get("start"), "start"), point3(spec.get("end"), "end")), False
                )
                added.append({"index": gid, "type": kind})
            elif kind == "circle":
                circle = Part.Circle(point3(spec.get("center"), "center"), FreeCAD.Vector(0, 0, 1), _positive(spec, "radius"))
                added.append({"index": sketch.addGeometry(circle, False), "type": kind})
            elif kind == "arc":
                start = math.radians(float(spec.get("start_angle_deg", spec.get("start_angle", 0.0))))
                end = math.radians(float(spec.get("end_angle_deg", spec.get("end_angle", 90.0))))
                circle = Part.Circle(point3(spec.get("center"), "center"), FreeCAD.Vector(0, 0, 1), _positive(spec, "radius"))
                added.append({"index": sketch.addGeometry(Part.ArcOfCircle(circle, start, end), False), "type": kind})
            elif kind == "point":
                added.append({"index": sketch.addGeometry(Part.Point(point3(spec.get("point"), "point")), False), "type": kind})
            elif kind == "rectangle":
                added.append({"type": kind, **_add_rectangle(sketch, spec)})
            elif kind == "polyline":
                added.append({"type": kind, **_add_polyline(sketch, spec)})
            else:
                raise ProtocolError(INVALID_PARAMS, f"Unknown geometry type: {kind}", {"index": index})
        except ProtocolError:
            raise
        except Exception as exc:
            raise ProtocolError(OPERATION_FAILED, f"Geometry {index} failed: {exc}", {"index": index, "spec": spec}) from exc
    doc.recompute()
    return {"sketch": sketch.Name, "added": added, "summary": sketch_summary(sketch), "solve": solve(sketch)}


def _add_rectangle(sketch, spec: dict) -> dict:
    c1, c2 = spec.get("corner1"), spec.get("corner2")
    if not (isinstance(c1, (list, tuple)) and isinstance(c2, (list, tuple))):
        raise ProtocolError(INVALID_PARAMS, "rectangle requires corner1 and corner2 as [x, y]")
    x1, x2 = sorted((float(c1[0]), float(c2[0])))
    y1, y2 = sorted((float(c1[1]), float(c2[1])))
    pts = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
    ids = []
    for i in range(4):
        a, b = pts[i], pts[(i + 1) % 4]
        ids.append(sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(a[0], a[1], 0), FreeCAD.Vector(b[0], b[1], 0)), False))
    constraints = []
    for i in range(4):
        constraints.append(sketch.addConstraint(Sketcher.Constraint("Coincident", ids[i], 2, ids[(i + 1) % 4], 1)))
    constraints.append(sketch.addConstraint(Sketcher.Constraint("Horizontal", ids[0])))
    constraints.append(sketch.addConstraint(Sketcher.Constraint("Vertical", ids[1])))
    constraints.append(sketch.addConstraint(Sketcher.Constraint("Horizontal", ids[2])))
    constraints.append(sketch.addConstraint(Sketcher.Constraint("Vertical", ids[3])))
    return {"indices": ids, "constraints": constraints}


def _add_polyline(sketch, spec: dict) -> dict:
    points = spec.get("points")
    if not isinstance(points, list) or len(points) < 2:
        raise ProtocolError(INVALID_PARAMS, "polyline requires at least two points")
    closed = bool(spec.get("closed", False))
    pts = [point3(p, f"points[{i}]") for i, p in enumerate(points)]
    ids = []
    for i in range(len(pts) - 1):
        ids.append(sketch.addGeometry(Part.LineSegment(pts[i], pts[i + 1]), False))
    if closed:
        ids.append(sketch.addGeometry(Part.LineSegment(pts[-1], pts[0]), False))
    constraints = []
    for i in range(len(ids) - 1):
        constraints.append(sketch.addConstraint(Sketcher.Constraint("Coincident", ids[i], 2, ids[i + 1], 1)))
    if closed and len(ids) > 2:
        constraints.append(sketch.addConstraint(Sketcher.Constraint("Coincident", ids[-1], 2, ids[0], 1)))
    return {"indices": ids, "constraints": constraints}
