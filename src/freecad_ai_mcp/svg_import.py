"""SVG vector drawing import (Phase 15).

SVG paths are converted into the same line/arc Segment/Loop model used by the
DXF importer, then classified into one or more closed profiles. Open paths
(dimension lines, center lines, text outlines, etc.) are ignored with warnings.
"""
from __future__ import annotations

import math
from pathlib import Path

from .compiler.wire import Point2D
from .dxf_import.parser import (
    DxfAnalysis,
    DxfImportError,
    Loop,
    Segment,
    _chain_segments,
    _classify_profiles,
)

_MAX_FILE_BYTES = 32 * 1024 * 1024
# svgelements reifies SVG user units at 96 CSS px/inch; convert to mm.
_SVG_PX_TO_MM = 25.4 / 96.0


def _point(value) -> Point2D:
    return (float(value.x), float(value.y))


def _scaled(value, factor: float) -> Point2D:
    x, y = _point(value)
    return (x * factor, y * factor)


def _full_circle_arc(arc) -> bool:
    start, end = _point(arc.start), _point(arc.end)
    radius = max(float(getattr(arc, "rx", 0.0)), 1.0)
    return (
        math.hypot(start[0] - end[0], start[1] - end[1]) < max(1e-3, radius * 0.01)
        and abs(abs(float(arc.sweep)) - 2 * math.pi) < 1e-2
    )


def _path_to_geometry(path, factor: float, warnings: list[str]) -> tuple[list[Segment], list[Loop]]:
    from svgelements import Arc, Close, CubicBezier, Line, Move, QuadraticBezier

    segments: list[Segment] = []
    circles: list[Loop] = []
    layer = str(getattr(path, "id", "") or "SVG")
    current_start: Point2D | None = None
    current: Point2D | None = None
    curve_warned = False

    for item in path.segments():
        if isinstance(item, Move):
            current = _scaled(item.end, factor)
            current_start = current
        elif isinstance(item, Line):
            start, end = _scaled(item.start, factor), _scaled(item.end, factor)
            segments.append(Segment("line", start, end, layer=layer, source="SVG"))
            current = end
        elif isinstance(item, Arc):
            if _full_circle_arc(item):
                center = _point(item.center)
                radius = float(item.rx)
                circles.append(Loop(center=(center[0] * factor, center[1] * factor), radius=radius * factor, layer=layer))
                current = None
                current_start = None
                continue
            start, end = _scaled(item.start, factor), _scaled(item.end, factor)
            mid = _scaled(item.point(0.5), factor)
            segments.append(Segment("arc", start, end, mid, layer=layer, source="SVG"))
            current = end
        elif isinstance(item, (CubicBezier, QuadraticBezier)):
            if not curve_warned:
                warnings.append("SVG_CURVES_TESSELLATED: bezier curves are approximated with line segments.")
                curve_warned = True
            previous = _scaled(item.start, factor)
            steps = 12
            for index in range(1, steps + 1):
                point = _scaled(item.point(index / steps), factor)
                segments.append(Segment("line", previous, point, layer=layer, source="SVG"))
                previous = point
            current = previous
        elif isinstance(item, Close):
            if current is not None and current_start is not None:
                if math.hypot(current[0] - current_start[0], current[1] - current_start[1]) > 1e-9:
                    segments.append(Segment("line", current, current_start, layer=layer, source="SVG"))
                current = current_start
    return segments, circles


def analyze_svg(
    path: str | Path,
    *,
    scale: float = 1.0,
    tolerance: float = 0.01,
    include_preview: bool = True,
    layer: str | None = None,
) -> DxfAnalysis:
    source = Path(path).expanduser().resolve()
    if not source.is_file():
        raise DxfImportError("SVG_NOT_FOUND", f"SVG file not found: {source}")
    if source.suffix.lower() != ".svg":
        raise DxfImportError("SVG_EXTENSION", "Only .svg files are supported by the SVG importer.")
    if source.stat().st_size > _MAX_FILE_BYTES:
        raise DxfImportError("SVG_TOO_LARGE", f"SVG file exceeds {_MAX_FILE_BYTES} bytes.")
    if not (0 < float(scale) <= 1000):
        raise DxfImportError("SVG_SCALE_INVALID", "scale must be in (0, 1000].")
    try:
        from svgelements import Path as SvgPath
        from svgelements import SVG
    except ImportError as exc:  # pragma: no cover
        raise DxfImportError(
            "SVG_DEPENDENCY_MISSING",
            "SVG support requires the optional 'svgelements' dependency.",
            hint='Install with: .\\.venv\\Scripts\\python.exe -m pip install -e ".[vector]"',
        ) from exc

    try:
        svg = SVG.parse(str(source), ppi=96.0)
    except Exception as exc:
        raise DxfImportError("SVG_PARSE_FAILED", f"Could not parse SVG: {exc}") from exc

    factor = _SVG_PX_TO_MM * float(scale)
    warnings: list[str] = []
    segments: list[Segment] = []
    circles: list[Loop] = []
    layers: set[str] = set()
    paths = [element for element in svg.elements() if isinstance(element, SvgPath)]
    if layer:
        paths = [element for element in paths if str(getattr(element, "id", "") or "") == layer]
        if not paths:
            raise DxfImportError(
                "SVG_LAYER_NOT_FOUND",
                f"No SVG path with id/layer {layer!r}.",
                hint="Use the path id present in the SVG, or remove 'layer'.",
            )
    for path_element in paths:
        layers.add(str(getattr(path_element, "id", "") or "SVG"))
        part_segments, part_circles = _path_to_geometry(path_element, factor, warnings)
        segments.extend(part_segments)
        circles.extend(part_circles)

    if not segments and not circles:
        raise DxfImportError(
            "SVG_NO_CLOSED_PROFILE",
            "No supported closed SVG path was found.",
            hint="Use Path/Line/Arc/Polygon outlines; open decoration paths are ignored.",
            details={"paths": len(paths)},
        )
    loops = _chain_segments(segments, max(float(tolerance), 1e-6), warnings, ignore_open=True) if segments else []
    loops.extend(circles)
    if not loops:
        raise DxfImportError(
            "SVG_NO_CLOSED_PROFILE",
            "No closed SVG contour remained after filtering open paths.",
            hint="Close the path (Z) or use Polygon/Rect/Circle shapes.",
            details={"warnings": warnings},
        )
    profiles = _classify_profiles(loops)
    return DxfAnalysis(
        path=str(source),
        units="mm",
        unit_source="svg_96dpi",
        scale=factor,
        entity_count=len(paths),
        layers=sorted(layers),
        loops=loops,
        profiles=profiles,
        warnings=warnings,
    )

