"""Pure-Python 2D wire helpers shared by the compiler and DXF importer.

The public FeatureSpec geometry is deliberately small:

- ``circle`` and ``rectangle`` are closed primitives;
- ``line`` and ``arc`` are open primitives;
- ``loop`` groups line/arc primitives into one closed wire.

No FreeCAD import happens in this module. Arc sampling is only used for
bounding boxes, hit tests and preview SVG; the bridge receives the original
three arc points (start/mid/end).
"""
from __future__ import annotations

import math
from typing import Any, Iterable

Point2D = tuple[float, float]
EPS = 1e-9


def as_point(value: Any) -> Point2D:
    return (float(value[0]), float(value[1]))


def _distance(a: Point2D, b: Point2D) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _circumcenter(start: Point2D, mid: Point2D, end: Point2D) -> tuple[Point2D, float] | None:
    ax, ay = start
    bx, by = mid
    cx, cy = end
    d = 2.0 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return None
    a2 = ax * ax + ay * ay
    b2 = bx * bx + by * by
    c2 = cx * cx + cy * cy
    ux = (a2 * (by - cy) + b2 * (cy - ay) + c2 * (ay - by)) / d
    uy = (a2 * (cx - bx) + b2 * (ax - cx) + c2 * (bx - ax)) / d
    center = (ux, uy)
    return center, math.hypot(ax - ux, ay - uy)


def arc_points(start: Point2D, mid: Point2D, end: Point2D, steps: int = 48) -> list[Point2D]:
    """Sample the arc through three points, preserving its start/end direction."""
    if _distance(start, mid) < EPS or _distance(mid, end) < EPS or _distance(start, end) < EPS:
        return [start, mid, end]
    result = _circumcenter(start, mid, end)
    if result is None:
        return [start, mid, end]
    center, radius = result
    a1 = math.atan2(start[1] - center[1], start[0] - center[0])
    a2 = math.atan2(mid[1] - center[1], mid[0] - center[0])
    a3 = math.atan2(end[1] - center[1], end[0] - center[0])
    sweep_ccw = (a3 - a1) % (2.0 * math.pi)
    mid_ccw = (a2 - a1) % (2.0 * math.pi)
    if mid_ccw <= sweep_ccw + 1e-9:
        sweep = sweep_ccw
    else:
        sweep = sweep_ccw - 2.0 * math.pi
    steps = max(2, int(steps))
    points = []
    for index in range(steps + 1):
        angle = a1 + sweep * index / steps
        points.append((center[0] + radius * math.cos(angle), center[1] + radius * math.sin(angle)))
    return points


def item_points(item: dict, *, steps: int = 48) -> list[Point2D]:
    kind = item.get("kind")
    if kind == "circle":
        center = as_point(item.get("center") or [0.0, 0.0])
        radius = float(item["radius"])
        return [
            (
                center[0] + radius * math.cos(2.0 * math.pi * index / steps),
                center[1] + radius * math.sin(2.0 * math.pi * index / steps),
            )
            for index in range(steps)
        ]
    if kind == "rectangle":
        center = as_point(item.get("center") or [0.0, 0.0])
        half_w = float(item["width"]) / 2.0
        half_h = float(item["height"]) / 2.0
        return [
            (center[0] - half_w, center[1] - half_h),
            (center[0] + half_w, center[1] - half_h),
            (center[0] + half_w, center[1] + half_h),
            (center[0] - half_w, center[1] + half_h),
        ]
    if kind == "line":
        return [as_point(item["start"]), as_point(item["end"])]
    if kind == "arc":
        return arc_points(as_point(item["start"]), as_point(item["mid"]), as_point(item["end"]), steps)
    return []



def item_bounds(item: dict) -> tuple[float, float, float, float] | None:
    points = item_points(item)
    if not points:
        return None
    return (
        min(point[0] for point in points),
        max(point[0] for point in points),
        min(point[1] for point in points),
        max(point[1] for point in points),
    )


def sketch_bounds(sketch: dict) -> tuple[float, float, float, float] | None:
    boxes = [box for box in (item_bounds(item) for item in sketch.get("geometry", [])) if box]
    if not boxes:
        return None
    return (
        min(box[0] for box in boxes),
        max(box[1] for box in boxes),
        min(box[2] for box in boxes),
        max(box[3] for box in boxes),
    )


def loop_items(sketch: dict) -> dict[int, list[dict]]:
    groups: dict[int, list[dict]] = {}
    for item in sketch.get("geometry", []):
        if item.get("kind") not in {"line", "arc"}:
            continue
        loop = int(item.get("loop", 0))
        groups.setdefault(loop, []).append(item)
    return groups


def wire_errors(sketch: dict, *, decimals: int = 6) -> list[str]:
    """Return errors when line/arc groups are not closed degree-2 wires."""
    errors: list[str] = []
    for loop, items in sorted(loop_items(sketch).items()):
        degrees: dict[tuple[float, float], int] = {}
        for item in items:
            try:
                start = as_point(item["start"])
                end = as_point(item["end"])
            except Exception:
                errors.append(f"loop {loop}: line/arc is missing start/end")
                continue
            for point in (start, end):
                key = (round(point[0], decimals), round(point[1], decimals))
                degrees[key] = degrees.get(key, 0) + 1
        if any(count != 2 for count in degrees.values()):
            errors.append(
                f"loop {loop} is not a closed wire (endpoint degrees: "
                + ", ".join(str(value) for value in sorted(degrees.values()))
                + ")"
            )
        if len(items) < 2:
            errors.append(f"loop {loop} needs at least two line/arc primitives")
    return errors


def polygon_area(points: Iterable[Point2D]) -> float:
    values = list(points)
    if len(values) < 3:
        return 0.0
    total = 0.0
    for index, (x1, y1) in enumerate(values):
        x2, y2 = values[(index + 1) % len(values)]
        total += x1 * y2 - x2 * y1
    return total / 2.0


def polygon_bbox(points: Iterable[Point2D]) -> tuple[float, float, float, float]:
    values = list(points)
    return (
        min(point[0] for point in values),
        max(point[0] for point in values),
        min(point[1] for point in values),
        max(point[1] for point in values),
    )


def point_in_polygon(point: Point2D, polygon: list[Point2D]) -> bool:
    """Ray casting; points exactly on an edge may be ambiguous."""
    x, y = point
    inside = False
    for index, (x1, y1) in enumerate(polygon):
        x2, y2 = polygon[(index + 1) % len(polygon)]
        if (y1 > y) != (y2 > y):
            crossing = (x2 - x1) * (y - y1) / (y2 - y1) + x1
            if x < crossing:
                inside = not inside
    return inside
