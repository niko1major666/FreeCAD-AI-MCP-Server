"""ISO 5455 scale selection and sheet layout math (pure Python, no FreeCAD)."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

ISO_SCALE_FACTORS: dict[str, float] = {
    "50:1": 50.0,
    "20:1": 20.0,
    "10:1": 10.0,
    "5:1": 5.0,
    "2:1": 2.0,
    "1:1": 1.0,
    "1:2": 0.5,
    "1:5": 0.2,
    "1:10": 0.1,
    "1:20": 0.05,
    "1:50": 0.02,
    "1:100": 0.01,
}
ISO_SCALES = tuple(ISO_SCALE_FACTORS)

PAGE_SIZES_MM: dict[str, tuple[float, float]] = {
    "A4_landscape": (297.0, 210.0),
    "A4_portrait": (210.0, 297.0),
    "A3_landscape": (420.0, 297.0),
    "A3_portrait": (297.0, 420.0),
}

# left, right, bottom (title block), top
PAGE_MARGINS_MM = (15.0, 15.0, 25.0, 12.0)
MIN_SCALE_TRIGGER = 1e-9


class DrawingScaleError(ValueError):
    def __init__(self, code: str, message: str, *, details: dict | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


@dataclass(frozen=True)
class SheetLayout:
    template: str
    page_width: float
    page_height: float
    drawable_width: float
    drawable_height: float
    columns: int
    rows: int
    cell_width: float
    cell_height: float

    def center(self, index: int) -> tuple[float, float]:
        column = index % self.columns
        row = index // self.columns
        left = PAGE_MARGINS_MM[0]
        bottom = PAGE_MARGINS_MM[2]
        x = left + (column + 0.5) * self.cell_width
        y = bottom + (row + 0.5) * self.cell_height
        return (round(x, 3), round(y, 3))


def parse_scale(scale: str) -> float:
    try:
        return ISO_SCALE_FACTORS[str(scale)]
    except KeyError as exc:
        raise DrawingScaleError(
            "DRAWING_SCALE_INVALID",
            f"Scale {scale!r} is not in the ISO 5455 series.",
            details={"allowed": list(ISO_SCALES), "suggested": "1:1"},
        ) from exc


def layout_for(template: str, view_count: int) -> SheetLayout:
    if template not in PAGE_SIZES_MM:
        raise DrawingScaleError(
            "DRAWING_TEMPLATE_INVALID",
            f"Unknown sheet template {template!r}.",
            details={"allowed": sorted(PAGE_SIZES_MM)},
        )
    count = max(1, int(view_count))
    columns = 1 if count <= 1 else 2 if count <= 4 else 3
    rows = int(math.ceil(count / columns))
    width, height = PAGE_SIZES_MM[template]
    left, right, bottom, top = PAGE_MARGINS_MM
    drawable_width = max(1.0, width - left - right)
    drawable_height = max(1.0, height - bottom - top)
    return SheetLayout(
        template=template,
        page_width=width,
        page_height=height,
        drawable_width=drawable_width,
        drawable_height=drawable_height,
        columns=columns,
        rows=rows,
        cell_width=drawable_width / columns,
        cell_height=drawable_height / rows,
    )


def projected_requirements(size: Sequence[float]) -> tuple[float, float]:
    """Conservative width/height required by front/top/right views."""
    if len(size) != 3:
        raise DrawingScaleError("DRAWING_GEOMETRY_INVALID", "Source bbox must have three dimensions.")
    dx, dy, dz = (float(value) for value in size)
    if max(dx, dy, dz) <= MIN_SCALE_TRIGGER:
        raise DrawingScaleError(
            "DRAWING_GEOMETRY_INVALID",
            "Source bounding box is degenerate; cannot choose an ISO scale.",
            details={"size": [dx, dy, dz]},
        )
    return (max(dx, dy), max(dy, dz))


def select_scale(
    size: Sequence[float],
    template: str,
    view_count: int,
    requested: str = "auto",
) -> dict:
    """Choose the largest ISO 5455 scale that fits all requested views."""
    layout = layout_for(template, view_count)
    if requested and requested != "auto":
        factor = parse_scale(requested)
        return {
            "selected_scale": requested,
            "scale_factor": factor,
            "scale_source": "explicit",
            "candidates": [requested],
            "layout": layout,
        }

    required_width, required_height = projected_requirements(size)
    fit = min(layout.cell_width / required_width, layout.cell_height / required_height)
    fitting = [scale for scale in ISO_SCALES if ISO_SCALE_FACTORS[scale] <= fit + 1e-12]
    if not fitting:
        raise DrawingScaleError(
            "DRAWING_SCALE_OVERFLOW",
            "No ISO 5455 scale fits the requested views on this sheet.",
            details={
                "template": template,
                "view_count": int(view_count),
                "required_mm": [round(required_width, 3), round(required_height, 3)],
                "cell_mm": [round(layout.cell_width, 3), round(layout.cell_height, 3)],
                "suggested": "Use a larger template, fewer views, or an explicit smaller scale.",
            },
        )
    selected = fitting[0]
    return {
        "selected_scale": selected,
        "scale_factor": ISO_SCALE_FACTORS[selected],
        "scale_source": "auto",
        "candidates": fitting,
        "layout": layout,
    }
