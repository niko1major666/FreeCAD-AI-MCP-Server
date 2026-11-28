"""DrawingSpec -> TechDraw plan -> bridge-ready payload (pure Python, no FreeCAD)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .drawing_schema import SCHEMA_ID, validate_drawing_spec
from .drawing_scale import DrawingScaleError, layout_for, parse_scale, select_scale

VIEW_DIRECTIONS: dict[str, tuple[tuple[float, float, float], tuple[float, float, float]]] = {
    "front": ((0.0, -1.0, 0.0), (1.0, 0.0, 0.0)),
    "rear": ((0.0, 1.0, 0.0), (-1.0, 0.0, 0.0)),
    "top": ((0.0, 0.0, 1.0), (1.0, 0.0, 0.0)),
    "bottom": ((0.0, 0.0, -1.0), (1.0, 0.0, 0.0)),
    "right": ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    "left": ((-1.0, 0.0, 0.0), (0.0, -1.0, 0.0)),
    "isometric": ((1.0, -1.0, 1.0), (1.0, 1.0, 0.0)),
}
VIEW_LABELS = {
    "front": "Front",
    "rear": "Rear",
    "top": "Top",
    "bottom": "Bottom",
    "right": "Right",
    "left": "Left",
    "isometric": "Isometric",
}
OUTPUT_FORMATS = ("pdf", "svg", "dxf")

DRAWING_SCHEMA_INVALID = "DRAWING_SCHEMA_INVALID"
DRAWING_GEOMETRY_INVALID = "DRAWING_GEOMETRY_INVALID"
DRAWING_SCALE_INVALID = "DRAWING_SCALE_INVALID"
DRAWING_SCALE_OVERFLOW = "DRAWING_SCALE_OVERFLOW"
DRAWING_TEMPLATE_INVALID = "DRAWING_TEMPLATE_INVALID"
DRAWING_OUTPUT_EXTENSION = "DRAWING_OUTPUT_EXTENSION"
DRAWING_DIMENSIONS_UNSUPPORTED = "DRAWING_DIMENSIONS_UNSUPPORTED"
DRAWING_DIMENSION_REQUEST_INVALID = "DRAWING_DIMENSION_REQUEST_INVALID"
DRAWING_DIMENSION_VIEW_UNKNOWN = "DRAWING_DIMENSION_VIEW_UNKNOWN"

WARN_GEOMETRY_UNAVAILABLE = "DRAWING_GEOMETRY_UNAVAILABLE"
WARN_DIMENSIONS_PARTIAL = "DRAWING_DIMENSIONS_PARTIAL"
WARN_VIEW_OUTSIDE_SHEET = "DRAWING_VIEW_OUTSIDE_SHEET"
WARN_SCALE_OVERFLOW = "DRAWING_SCALE_OVERFLOW_WARNING"
WARN_DIMENSION_REQUESTS_IGNORED = "DRAWING_DIMENSION_REQUESTS_IGNORED"

DIMENSION_KINDS = ("longest", "length", "width", "diameter", "radius", "chain")


class DrawingCompileError(ValueError):
    """Structured drawing compile failure (MCP ``isError`` with code/hint)."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        hint: str | None = None,
        details: Any = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.details = details
        self.retryable = retryable

    def as_dict(self) -> dict:
        data: dict = {"code": self.code, "message": self.message, "retryable": self.retryable}
        if self.hint:
            data["hint"] = self.hint
        if self.details:
            data["details"] = self.details
        return data


def _unit(vector: Sequence[float]) -> list[float]:
    length = sum(float(value) ** 2 for value in vector) ** 0.5
    if length < 1e-12:
        return [0.0, 0.0, 1.0]
    return [round(float(value) / length, 12) + 0.0 for value in vector]


def _page_name(source: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", source).strip("_") or "Drawing"
    if not cleaned[0].isalpha():
        cleaned = f"Drawing_{cleaned}"
    return f"{cleaned[:48]}_Drawing"


def _normalise_views(raw_views: Any) -> list[dict]:
    views: list[dict] = []
    counts: dict[str, int] = {}
    for index, raw in enumerate(raw_views or []):
        kind = str(raw.get("type") or "")
        counts[kind] = counts.get(kind, 0) + 1
        base = VIEW_LABELS.get(kind, kind.title())
        label = base if counts[kind] == 1 else f"{base}_{counts[kind]}"
        views.append(
            {
                "type": kind,
                "label": label,
                "position": str(raw.get("position") or "auto"),
                "index": index,
            }
        )
    return views


def _normalise_output(raw: Any) -> dict:
    output = dict(raw or {})
    fmt = str(output.get("format") or "").lower()
    path = str(output.get("path") or "")
    if fmt not in OUTPUT_FORMATS:
        raise DrawingCompileError(
            DRAWING_OUTPUT_EXTENSION,
            f"Unsupported output format {fmt!r}.",
            hint="Use format pdf, svg or dxf; this is the same value as the path extension.",
            details={"allowed": list(OUTPUT_FORMATS)},
        )
    suffix = Path(path).suffix.lower().lstrip(".")
    if suffix != fmt:
        raise DrawingCompileError(
            DRAWING_OUTPUT_EXTENSION,
            f"output.path extension {suffix!r} does not match format {fmt!r}.",
            hint=f"Use a path ending in .{fmt}.",
            details={"path": path, "format": fmt},
        )
    return {"format": fmt, "path": path}


def _normalise_dimension_requests(raw_requests: Any, views: list[dict], dimensions: str) -> tuple[list[dict], list[str]]:
    warnings: list[str] = []
    if raw_requests is None:
        raw_requests = []
    if not isinstance(raw_requests, list):
        raise DrawingCompileError(
            DRAWING_DIMENSION_REQUEST_INVALID,
            "dimension_requests must be an array.",
        )
    if dimensions != "explicit":
        if raw_requests:
            warnings.append(WARN_DIMENSION_REQUESTS_IGNORED)
        return [], warnings
    if not raw_requests:
        raise DrawingCompileError(
            DRAWING_DIMENSION_REQUEST_INVALID,
            "dimensions='explicit' requires at least one dimension request.",
            hint="Add dimension_requests[{view, kind}] or use dimensions='auto'.",
        )
    known_views = {
        str(view["type"]).lower(): view["type"] for view in views
    } | {
        str(view["label"]).lower(): view["type"] for view in views
    }
    requests: list[dict] = []
    for index, raw in enumerate(raw_requests):
        if not isinstance(raw, dict):
            raise DrawingCompileError(
                DRAWING_DIMENSION_REQUEST_INVALID,
                f"dimension_requests[{index}] must be an object.",
            )
        view_name = str(raw.get("view") or "").strip()
        kind = str(raw.get("kind") or "").strip().lower()
        if not view_name or kind not in DIMENSION_KINDS:
            raise DrawingCompileError(
                DRAWING_DIMENSION_REQUEST_INVALID,
                f"dimension_requests[{index}] needs a valid view and kind.",
                details={"allowed": list(DIMENSION_KINDS)},
            )
        view_type = known_views.get(view_name.lower())
        if view_type is None:
            raise DrawingCompileError(
                DRAWING_DIMENSION_VIEW_UNKNOWN,
                f"dimension_requests[{index}] references unknown view {view_name!r}.",
                details={"available": sorted({view["type"] for view in views})},
            )
        requests.append(
            {
                "view": view_type,
                "kind": kind,
                "all": bool(raw.get("all", True)),
            }
        )
    return requests, warnings


def _layout_positions(views: list[dict], layout) -> list[str]:
    warnings: list[str] = []
    for view in views:
        position = view["position"]
        if position == "auto":
            x, y = layout.center(view["index"])
        else:
            try:
                x_text, y_text = position.split(",", 1)
                x, y = float(x_text), float(y_text)
            except ValueError as exc:
                raise DrawingCompileError(
                    DRAWING_VIEW_OUTSIDE_SHEET,
                    f"View {view['label']!r} has invalid position {position!r}.",
                    hint="Use 'auto' or 'x,y' in millimetres.",
                ) from exc
            if not (0.0 <= x <= layout.page_width and 0.0 <= y <= layout.page_height):
                warnings.append(f"{WARN_VIEW_OUTSIDE_SHEET}:{view['label']}")
        direction, x_direction = VIEW_DIRECTIONS[view["type"]]
        view["x"] = round(x, 3)
        view["y"] = round(y, 3)
        view["direction"] = _unit(direction)
        view["x_direction"] = _unit(x_direction)
    return warnings
@dataclass
class DrawingPlan:
    spec: dict
    name: str
    source: str
    template: str
    document: str | None
    views: list[dict]
    selected_scale: str
    scale_factor: float
    scale_source: str
    dimensions: str
    dimension_requests: list[dict]
    output: dict
    layout: Any
    candidates: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def payload(self, document: str | None = None) -> dict:
        """Bridge ``drawing.create`` payload; semantic views only, no raw topology."""
        return {
            "document": document or self.document,
            "name": self.name,
            "source": self.source,
            "template": self.template,
            "scale": self.selected_scale,
            "scale_factor": self.scale_factor,
            "scale_source": self.scale_source,
            "views": [
                {
                    "type": view["type"],
                    "label": view["label"],
                    "direction": list(view["direction"]),
                    "x_direction": list(view["x_direction"]),
                    "x": view["x"],
                    "y": view["y"],
                    "scale": self.selected_scale,
                    "scale_factor": self.scale_factor,
                }
                for view in self.views
            ],
            "dimensions": self.dimensions,
            "dimension_requests": list(self.dimension_requests),
            "output": dict(self.output),
            "warnings": list(self.warnings),
        }

    def summary(self) -> dict:
        return {
            "name": self.name,
            "source": self.source,
            "template": self.template,
            "document": self.document,
            "views": [
                {
                    "type": view["type"],
                    "label": view["label"],
                    "x": view["x"],
                    "y": view["y"],
                }
                for view in self.views
            ],
            "selected_scale": self.selected_scale,
            "scale_factor": self.scale_factor,
            "scale_source": self.scale_source,
            "scale_candidates": list(self.candidates),
            "dimensions": self.dimensions,
            "dimension_requests": list(self.dimension_requests),
            "output": dict(self.output),
            "layout": {
                "page_mm": [self.layout.page_width, self.layout.page_height],
                "drawable_mm": [
                    round(self.layout.drawable_width, 3),
                    round(self.layout.drawable_height, 3),
                ],
                "grid": [self.layout.columns, self.layout.rows],
            },
            "warnings": list(self.warnings),
        }

def compile_drawing(
    spec: Mapping[str, Any],
    *,
    geometry: Mapping[str, Any] | None = None,
    document: str | None = None,
) -> DrawingPlan:
    """Validate, scale and lay out a DrawingSpec. Raises :class:`DrawingCompileError`."""
    schema_errors = validate_drawing_spec(spec)
    if schema_errors:
        raise DrawingCompileError(
            DRAWING_SCHEMA_INVALID,
            "DrawingSpec failed JSON Schema validation.",
            hint=f"Read {SCHEMA_ID} for the exact shape.",
            details=schema_errors[:10],
        )

    source = str(spec["source"])
    template = str(spec["template"])
    views = _normalise_views(spec.get("views"))
    output = _normalise_output(spec.get("output"))
    dimensions = str(spec.get("dimensions") or "auto")
    dimension_requests, request_warnings = _normalise_dimension_requests(
        spec.get("dimension_requests"), views, dimensions
    )
    requested = str(spec.get("scale") or "auto")
    warnings: list[str] = list(request_warnings)

    try:
        layout = layout_for(template, len(views))
    except DrawingScaleError as exc:
        raise DrawingCompileError(exc.code, exc.message, details=exc.details) from exc

    candidates: list[str] = []
    if requested == "auto":
        if geometry is None:
            selected = "auto"
            factor = 1.0
            scale_source = "auto"
            warnings.append(WARN_GEOMETRY_UNAVAILABLE)
        else:
            size = geometry.get("size")
            if not size:
                raise DrawingCompileError(
                    DRAWING_GEOMETRY_INVALID,
                    "Source geometry has no bbox size; cannot choose an ISO scale.",
                    hint="Pass an existing part or assembly with a valid shape.",
                )
            try:
                selected_info = select_scale(size, template, len(views), requested="auto")
            except DrawingScaleError as exc:
                code = DRAWING_SCALE_OVERFLOW if exc.code == "DRAWING_SCALE_OVERFLOW" else exc.code
                raise DrawingCompileError(code, exc.message, details=exc.details) from exc
            selected = selected_info["selected_scale"]
            factor = float(selected_info["scale_factor"])
            scale_source = "auto"
            candidates = list(selected_info["candidates"])
            layout = selected_info["layout"]
    else:
        try:
            factor = parse_scale(requested)
        except DrawingScaleError as exc:
            raise DrawingCompileError(exc.code, exc.message, details=exc.details) from exc
        selected = requested
        scale_source = "explicit"
        candidates = [selected]
        if geometry is not None and geometry.get("size"):
            size = geometry["size"]
            required_width = float(size[0])
            required_height = float(size[2])
            if (
                required_width * factor > layout.cell_width + 1e-6
                or required_height * factor > layout.cell_height + 1e-6
            ):
                warnings.append(f"{WARN_SCALE_OVERFLOW}:{selected}")

    warnings.extend(_layout_positions(views, layout))
    if dimensions in ("auto", "explicit"):
        warnings.append(WARN_DIMENSIONS_PARTIAL)

    return DrawingPlan(
        spec=dict(spec),
        name=_page_name(source),
        source=source,
        template=template,
        document=document or spec.get("document"),
        views=views,
        selected_scale=selected,
        scale_factor=factor,
        scale_source=scale_source,
        dimensions=dimensions,
        dimension_requests=dimension_requests,
        output=output,
        layout=layout,
        candidates=candidates,
        warnings=list(dict.fromkeys(warnings)),
    )

