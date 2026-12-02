"""Parse a 2D DXF into closed loops and a deterministic 2.5D plan.

Phase 12 intentionally supports *single-view* prismatic parts:

- entities: LINE, ARC, CIRCLE, LWPOLYLINE, 2D POLYLINE;
- INSERT block references are expanded recursively (depth <= 8);
- layers filter, units/scale, endpoint tolerance;
- one outer closed profile + zero or more interior holes;
- exact LINE/ARC segments are preserved (bulges become arcs).

Multiple independent outer profiles and nested islands are rejected with
actionable errors rather than silently choosing one. Text, dimensions, hatches
and splines are ignored with warnings.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..compiler.wire import Point2D, point_in_polygon, polygon_area, polygon_bbox

_UNIT_FACTORS = {
    "in": 25.4,
    "inch": 25.4,
    "inches": 25.4,
    "ft": 304.8,
    "foot": 304.8,
    "mm": 1.0,
    "cm": 10.0,
    "m": 1000.0,
}
_HEADER_UNITS = {1: "in", 2: "ft", 4: "mm", 5: "cm", 6: "m"}
_SUPPORTED = {"LINE", "ARC", "CIRCLE", "LWPOLYLINE", "POLYLINE"}
_MAX_FILE_BYTES = 32 * 1024 * 1024


class DxfImportError(ValueError):
    """Structured DXF import failure surfaced as an MCP error."""

    def __init__(self, code: str, message: str, *, hint: str | None = None, details: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.details = details

    def as_dict(self) -> dict:
        data: dict = {"code": self.code, "message": self.message}
        if self.hint:
            data["hint"] = self.hint
        if self.details:
            data["details"] = self.details
        return data


@dataclass
class Segment:
    kind: str  # line | arc
    start: Point2D
    end: Point2D
    mid: Point2D | None = None
    layer: str = ""
    source: str = ""

    def reversed(self) -> "Segment":
        return Segment(self.kind, self.end, self.start, self.mid, self.layer, self.source)

    def points(self) -> list[Point2D]:
        if self.kind == "arc":
            if self.mid is None:
                return [self.start, self.end]
            from ..compiler.wire import arc_points

            return arc_points(self.start, self.mid, self.end)
        return [self.start, self.end]


@dataclass
class Loop:
    segments: list[Segment] = field(default_factory=list)
    center: Point2D | None = None
    radius: float | None = None
    layer: str = ""
    depth: int = 0

    @property
    def is_circle(self) -> bool:
        return self.center is not None and self.radius is not None

    @property
    def points(self) -> list[Point2D]:
        if self.is_circle:
            cx, cy = self.center  # type: ignore[misc]
            radius = float(self.radius)  # type: ignore[arg-type]
            return [
                (
                    cx + radius * math.cos(2.0 * math.pi * index / 64),
                    cy + radius * math.sin(2.0 * math.pi * index / 64),
                )
                for index in range(64)
            ]
        result: list[Point2D] = []
        for segment in self.segments:
            points = segment.points()
            if result and _near(result[-1], points[0], 1e-9):
                points = points[1:]
            result.extend(points)
        return result

    @property
    def bbox(self) -> tuple[float, float, float, float]:
        return polygon_bbox(self.points)

    @property
    def area(self) -> float:
        return abs(polygon_area(self.points))

    def summary(self) -> dict:
        box = self.bbox
        return {
            "kind": "circle" if self.is_circle else "wire",
            "layer": self.layer,
            "area": round(self.area, 6),
            "bbox": [round(value, 6) for value in box],
            "segments": 0 if self.is_circle else len(self.segments),
            "depth": self.depth,
        }


@dataclass
class Profile:
    """One independent outer contour and the holes nested inside it."""

    outer: Loop
    holes: list[Loop] = field(default_factory=list)

    def summary(self) -> dict:
        return {
            "outer": self.outer.summary(),
            "holes": [hole.summary() for hole in self.holes],
            "hole_count": len(self.holes),
        }


def _near(a: Point2D, b: Point2D, tolerance: float) -> bool:
    return math.hypot(a[0] - b[0], a[1] - b[1]) <= tolerance


def _pair(value: Any) -> Point2D:
    return (float(value[0]), float(value[1]))


def _unit_info(doc, requested: str, warnings: list[str]) -> tuple[float, str, str]:
    value = str(requested or "auto").strip().lower()
    if value not in {"auto", *_UNIT_FACTORS}:
        raise DxfImportError(
            "DXF_UNITS_INVALID",
            f"Unknown units {requested!r}.",
            hint="Use auto, mm, cm, m, in, inch or ft.",
        )
    if value != "auto":
        return _UNIT_FACTORS[value], value, "override"
    header = int(doc.header.get("$INSUNITS", 0) or 0)
    name = _HEADER_UNITS.get(header)
    if name is None:
        warnings.append("DXF_UNITS_UNKNOWN: $INSUNITS is missing/unsupported; assuming mm.")
        return 1.0, "mm", "default"
    return _UNIT_FACTORS[name], name, "header"


def _arc_from_angles(
    center: Point2D,
    radius: float,
    start_angle: float,
    end_angle: float,
    *,
    factor: float,
    layer: str,
    source: str,
) -> Segment:
    sweep = (end_angle - start_angle) % (2.0 * math.pi)
    if sweep < 1e-12:
        sweep = 2.0 * math.pi
    mid_angle = start_angle + sweep / 2.0
    raw_start = (center[0] + radius * math.cos(start_angle), center[1] + radius * math.sin(start_angle))
    raw_mid = (center[0] + radius * math.cos(mid_angle), center[1] + radius * math.sin(mid_angle))
    raw_end = (center[0] + radius * math.cos(end_angle), center[1] + radius * math.sin(end_angle))
    return Segment(
        "arc",
        (raw_start[0] * factor, raw_start[1] * factor),
        (raw_end[0] * factor, raw_end[1] * factor),
        (raw_mid[0] * factor, raw_mid[1] * factor),
        layer,
        source,
    )


def _bulge_arc(
    start: Point2D,
    end: Point2D,
    bulge: float,
    *,
    factor: float,
    layer: str,
    source: str,
) -> Segment:
    from ezdxf.math import bulge_to_arc

    center, _a1, _a3, radius = bulge_to_arc(start, end, bulge)
    cx, cy = float(center.x), float(center.y)
    a_start = math.atan2(start[1] - cy, start[0] - cx)
    a_end = math.atan2(end[1] - cy, end[0] - cx)
    if bulge > 0:
        sweep = (a_end - a_start) % (2.0 * math.pi)
    else:
        sweep = -((a_start - a_end) % (2.0 * math.pi))
    mid_angle = a_start + sweep / 2.0
    raw_mid = (cx + radius * math.cos(mid_angle), cy + radius * math.sin(mid_angle))
    return Segment(
        "arc",
        (start[0] * factor, start[1] * factor),
        (end[0] * factor, end[1] * factor),
        (raw_mid[0] * factor, raw_mid[1] * factor),
        layer,
        source,
    )




def _line_segment(start: Point2D, end: Point2D, *, factor: float, layer: str, source: str) -> Segment:
    return Segment(
        "line",
        (start[0] * factor, start[1] * factor),
        (end[0] * factor, end[1] * factor),
        None,
        layer,
        source,
    )


def _entity_segments(entity, *, factor: float, warnings: list[str]) -> list[Segment]:
    kind = entity.dxftype()
    layer = str(entity.dxf.get("layer", "0"))
    if kind == "LINE":
        return [
            _line_segment(
                _pair(entity.dxf.start),
                _pair(entity.dxf.end),
                factor=factor,
                layer=layer,
                source="LINE",
            )
        ]
    if kind == "ARC":
        center = _pair(entity.dxf.center)
        return [
            _arc_from_angles(
                center,
                float(entity.dxf.radius),
                math.radians(float(entity.dxf.start_angle)),
                math.radians(float(entity.dxf.end_angle)),
                factor=factor,
                layer=layer,
                source="ARC",
            )
        ]
    if kind == "LWPOLYLINE":
        points = list(entity.get_points("xyb"))
        if len(points) < 2:
            warnings.append(f"DXF_SKIPPED_DEGENERATE: {kind} on layer {layer} has fewer than 2 points")
            return []
        closed = bool(entity.closed)
        count = len(points) if closed else len(points) - 1
        segments: list[Segment] = []
        for index in range(count):
            x1, y1, bulge = points[index]
            x2, y2, _ = points[(index + 1) % len(points)]
            start, end = (float(x1), float(y1)), (float(x2), float(y2))
            if _near(start, end, 1e-12):
                continue
            if abs(float(bulge)) < 1e-12:
                segments.append(_line_segment(start, end, factor=factor, layer=layer, source="LWPOLYLINE"))
            else:
                segments.append(
                    _bulge_arc(
                        start,
                        end,
                        float(bulge),
                        factor=factor,
                        layer=layer,
                        source="LWPOLYLINE",
                    )
                )
        return segments
    if kind == "POLYLINE":
        if bool(getattr(entity, "is_3d_polyline", False)):
            warnings.append(f"DXF_SKIPPED_3D_POLYLINE: layer {layer}")
            return []
        vertices = [_pair(vertex.dxf.location) for vertex in entity.vertices]
        if len(vertices) < 2:
            warnings.append(f"DXF_SKIPPED_DEGENERATE: POLYLINE on layer {layer} has fewer than 2 vertices")
            return []
        closed = bool(entity.is_closed)
        count = len(vertices) if closed else len(vertices) - 1
        return [
            _line_segment(
                vertices[index],
                vertices[(index + 1) % len(vertices)],
                factor=factor,
                layer=layer,
                source="POLYLINE",
            )
            for index in range(count)
            if not _near(vertices[index], vertices[(index + 1) % len(vertices)], 1e-12)
        ]
    return []


def _chain_segments(
    segments: list[Segment],
    tolerance: float,
    warnings: list[str],
    *,
    ignore_open: bool = False,
) -> list[Loop]:
    remaining = list(segments)
    loops: list[Loop] = []
    while remaining:
        first = remaining.pop(0)
        chain = [first]
        start = first.start
        end = first.end
        while not _near(end, start, tolerance):
            candidates = [
                index
                for index, segment in enumerate(remaining)
                if _near(segment.start, end, tolerance) or _near(segment.end, end, tolerance)
            ]
            if not candidates:
                if ignore_open:
                    warnings.append(
                        "VECTOR_OPEN_CONTOUR_IGNORED: "
                        f"{len(chain)} segment(s) ending near {list(round(value, 6) for value in end)}"
                    )
                    break
                raise DxfImportError(
                    "DXF_OPEN_PROFILE",
                    "A DXF contour is open; cannot build a closed sketch.",
                    hint="Close the contour or increase tolerance; open contours are not extruded.",
                    details={"start": list(start), "end": list(end), "segments_in_chain": len(chain)},
                )
            if len(candidates) > 1:
                warnings.append(
                    f"DXF_AMBIGUOUS_JUNCTION: {len(candidates)} candidates at {list(round(value, 6) for value in end)}; "
                    "using the first chain candidate."
                )
            index = candidates[0]
            candidate = remaining.pop(index)
            if _near(candidate.end, end, tolerance):
                candidate = candidate.reversed()
            elif not _near(candidate.start, end, tolerance):
                raise DxfImportError("DXF_OPEN_PROFILE", "Could not orient a contour segment.")
            candidate.start = end
            chain.append(candidate)
            end = candidate.end
            if len(chain) > 10000:
                raise DxfImportError("DXF_CONTOUR_TOO_COMPLEX", "A DXF contour has more than 10000 segments.")
        if not _near(end, start, tolerance):
            if ignore_open:
                continue
            raise DxfImportError(
                "DXF_OPEN_PROFILE",
                "A DXF contour is open; cannot build a closed sketch.",
                hint="Close the contour or increase tolerance; open contours are not extruded.",
                details={"start": list(start), "end": list(end), "segments_in_chain": len(chain)},
            )
        chain[-1].end = start
        loops.append(Loop(segments=chain, layer=first.layer))
    return loops


def _bbox_contains(outer: tuple[float, float, float, float], inner: tuple[float, float, float, float]) -> bool:
    return (
        inner[0] >= outer[0] - 1e-6
        and inner[1] <= outer[1] + 1e-6
        and inner[2] >= outer[2] - 1e-6
        and inner[3] <= outer[3] + 1e-6
    )


def _classify_profiles(loops: list[Loop]) -> list[Profile]:
    for loop in loops:
        loop.depth = sum(
            1
            for other in loops
            if other is not loop
            and other.area > loop.area
            and _bbox_contains(other.bbox, loop.bbox)
            and point_in_polygon(loop.points[0], other.points)
        )
    outers = [loop for loop in loops if loop.depth == 0]
    if not outers:
        raise DxfImportError(
            "DXF_NO_OUTER_PROFILE",
            "No outer closed profile was found.",
            hint="Check that the outer contour is closed and on the selected layer.",
        )
    nested = [loop for loop in loops if loop.depth > 1]
    if nested:
        raise DxfImportError(
            "DXF_NESTED_ISLANDS",
            "Nested islands (a hole inside a hole) are not supported yet.",
            hint="Split the drawing into simpler parts or remove the island.",
            details={"islands": [loop.summary() for loop in nested[:10]]},
        )
    holes = [loop for loop in loops if loop.depth == 1]
    profiles: list[Profile] = []
    assigned: set[int] = set()
    for outer in sorted(outers, key=lambda loop: (round(loop.bbox[0], 6), round(loop.bbox[2], 6), -loop.area)):
        inside = [
            hole
            for hole in holes
            if id(hole) not in assigned
            and _bbox_contains(outer.bbox, hole.bbox)
            and point_in_polygon(hole.points[0], outer.points)
        ]
        assigned.update(id(hole) for hole in inside)
        profiles.append(Profile(outer=outer, holes=sorted(inside, key=lambda loop: loop.area, reverse=True)))
    orphaned = [hole for hole in holes if id(hole) not in assigned]
    if orphaned:
        raise DxfImportError(
            "DXF_ORPHAN_HOLE",
            "A closed hole could not be assigned to any outer profile.",
            hint="Check overlapping/nested contours or isolate one part with a layer.",
            details={"holes": [hole.summary() for hole in orphaned[:10]]},
        )
    return profiles


def _svg_points(loop: Loop, y_max: float) -> str:
    return " ".join(f"{x:.6f},{y_max - y:.6f}" for x, y in loop.points)


def _preview_svg(profiles: list[Profile]) -> str:
    boxes = [profile.outer.bbox for profile in profiles]
    xmin = min(box[0] for box in boxes)
    xmax = max(box[1] for box in boxes)
    ymin = min(box[2] for box in boxes)
    ymax = max(box[3] for box in boxes)
    width, height = max(xmax - xmin, 1.0), max(ymax - ymin, 1.0)
    pad = max(width, height) * 0.06
    view_x, view_y = xmin - pad, ymin - pad
    view_w, view_h = width + 2 * pad, height + 2 * pad
    parts: list[str] = []
    for index, profile in enumerate(profiles):
        fill = "#dbeafe" if index % 2 == 0 else "#dcfce7"
        parts.append(
            f'<polygon points="{_svg_points(profile.outer, ymax)}" fill="{fill}" '
            'stroke="#58a6ff" stroke-width="1.5" />'
        )
        parts.extend(
            f'<polygon points="{_svg_points(hole, ymax)}" fill="#ffffff" '
            'stroke="#f97316" stroke-width="0.8" />'
            for hole in profile.holes
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view_x:.6f} {view_y:.6f} {view_w:.6f} {view_h:.6f}" '
        f'width="800" height="520">'
        f'<rect x="{view_x:.6f}" y="{view_y:.6f}" width="{view_w:.6f}" height="{view_h:.6f}" fill="#0d1117" />'
        + "".join(parts)
        + "</svg>"
    )


@dataclass
class DxfAnalysis:
    path: str
    units: str
    unit_source: str
    scale: float
    entity_count: int
    layers: list[str]
    loops: list[Loop]
    profiles: list[Profile]
    warnings: list[str]

    @property
    def outer(self) -> Loop:
        """First profile outer (backward-compatible convenience)."""
        return self.profiles[0].outer

    @property
    def holes(self) -> list[Loop]:
        """First profile holes (backward-compatible convenience)."""
        return self.profiles[0].holes

    @property
    def bbox(self) -> tuple[float, float, float, float]:
        boxes = [profile.outer.bbox for profile in self.profiles]
        return (
            min(box[0] for box in boxes),
            max(box[1] for box in boxes),
            min(box[2] for box in boxes),
            max(box[3] for box in boxes),
        )

    @property
    def preview_svg(self) -> str:
        return _preview_svg(self.profiles)

    def to_dict(self, *, include_preview: bool = True) -> dict:
        xmin, xmax, ymin, ymax = self.bbox
        data = {
            "path": self.path,
            "units": self.units,
            "unit_source": self.unit_source,
            "scale": self.scale,
            "entity_count": self.entity_count,
            "layers": self.layers,
            "loop_count": len(self.loops),
            "profile_count": len(self.profiles),
            "hole_count": sum(len(profile.holes) for profile in self.profiles),
            "profiles": [profile.summary() for profile in self.profiles],
            "outer": self.outer.summary(),
            "holes": [loop.summary() for loop in self.holes],
            "bbox": {
                "x": [round(xmin, 6), round(xmax, 6)],
                "y": [round(ymin, 6), round(ymax, 6)],
                "size": [round(xmax - xmin, 6), round(ymax - ymin, 6)],
            },
            "warnings": list(self.warnings),
        }
        if include_preview:
            data["preview_svg"] = self.preview_svg
        return data



def _expanded_entities(entity, warnings: list[str], depth: int = 0) -> list:
    """Expand INSERT block references into their transformed entities."""
    if entity.dxftype() != "INSERT":
        return [entity]
    if depth >= 8:
        warnings.append("DXF_BLOCK_DEPTH_EXCEEDED: nested INSERT depth >= 8")
        return []
    try:
        children = list(entity.virtual_entities())
    except Exception as exc:
        warnings.append(f"DXF_BLOCK_EXPAND_FAILED: {type(exc).__name__}: {exc}")
        return []
    expanded = []
    for child in children:
        expanded.extend(_expanded_entities(child, warnings, depth + 1))
    return expanded


def _analyze_entities(doc, factor: float, layer: str | None, warnings: list[str]):
    segments: list[Segment] = []
    circles: list[Loop] = []
    layers: set[str] = set()
    entity_count = 0
    unsupported: dict[str, int] = {}
    for top in doc.modelspace():
        entity_count += 1
        top_layer = str(top.dxf.get("layer", "0"))
        if layer and top_layer != layer:
            continue
        for entity in _expanded_entities(top, warnings):
            entity_layer = str(entity.dxf.get("layer", "0"))
            if entity_layer == "0" and top_layer != "0":
                entity_layer = top_layer
            if layer and entity_layer != layer:
                # Block geometry on layer 0 inherits the INSERT layer in most CAD
                # exports; keep the top-level filter authoritative.
                entity_layer = top_layer
            if entity.dxftype() not in _SUPPORTED:
                unsupported[entity.dxftype()] = unsupported.get(entity.dxftype(), 0) + 1
                continue
            layers.add(entity_layer)
            if entity.dxftype() == "CIRCLE":
                center = _pair(entity.dxf.center)
                circles.append(
                    Loop(
                        center=(center[0] * factor, center[1] * factor),
                        radius=float(entity.dxf.radius) * factor,
                        layer=entity_layer,
                    )
                )
                continue
            segments.extend(_entity_segments(entity, factor=factor, warnings=warnings))
    return segments, circles, layers, entity_count, unsupported


def analyze_dxf(
    path: str | Path,
    *,
    units: str = "auto",
    scale: float = 1.0,
    layer: str | None = None,
    tolerance: float = 0.01,
    include_preview: bool = True,
) -> DxfAnalysis:
    source = Path(path).expanduser().resolve()
    if not source.is_file():
        raise DxfImportError(
            "DXF_NOT_FOUND",
            f"DXF file not found: {source}",
            hint="Pass an absolute path to an existing .dxf file.",
        )
    if source.suffix.lower() != ".dxf":
        raise DxfImportError("DXF_EXTENSION", "Only .dxf files are supported in Phase 12.")
    if source.stat().st_size > _MAX_FILE_BYTES:
        raise DxfImportError("DXF_TOO_LARGE", f"DXF file exceeds {_MAX_FILE_BYTES} bytes.")
    if not (0 < float(scale) <= 1000):
        raise DxfImportError("DXF_SCALE_INVALID", "scale must be in (0, 1000].")

    try:
        import ezdxf
    except ImportError as exc:  # pragma: no cover - dependency guard
        raise DxfImportError(
            "DXF_DEPENDENCY_MISSING",
            "DXF support requires the optional 'ezdxf' dependency.",
            hint="Install with: .\\.venv\\Scripts\\python.exe -m pip install -e \".[dxf]\"",
        ) from exc

    try:
        doc = ezdxf.readfile(str(source))
    except Exception as exc:
        raise DxfImportError(
            "DXF_PARSE_FAILED",
            f"Could not parse DXF: {exc}",
            hint="Verify the file is a valid ASCII/binary DXF readable by ezdxf.",
        ) from exc

    warnings: list[str] = []
    factor, unit_name, unit_source = _unit_info(doc, units, warnings)
    factor *= float(scale)
    if layer and layer not in doc.layers:
        raise DxfImportError(
            "DXF_LAYER_NOT_FOUND",
            f"Layer {layer!r} does not exist.",
            hint="Choose one of the layer names returned in the details.",
            details={"layers": [item.dxf.name for item in doc.layers]},
        )

    segments, circles, layers, entity_count, unsupported = _analyze_entities(
        doc, factor, layer, warnings
    )

    if unsupported:
        summary = ", ".join(f"{name}×{count}" for name, count in sorted(unsupported.items()))
        warnings.append(f"DXF_UNSUPPORTED_ENTITIES_IGNORED: {summary}")
    if not segments and not circles:
        raise DxfImportError(
            "DXF_NO_CLOSED_PROFILE",
            "No supported closed geometry was found.",
            hint="Phase 12 supports LINE, ARC, CIRCLE, LWPOLYLINE and 2D POLYLINE contours.",
            details={"skipped_entities": unsupported, "layer_filter": layer},
        )

    loops = _chain_segments(segments, max(float(tolerance), 1e-6), warnings) if segments else []
    loops.extend(circles)
    profiles = _classify_profiles(loops)
    return DxfAnalysis(
        path=str(source),
        units=unit_name,
        unit_source=unit_source,
        scale=factor,
        entity_count=entity_count,
        layers=sorted(layers),
        loops=loops,
        profiles=profiles,
        warnings=warnings,
    )

