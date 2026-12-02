"""Turn a parsed DXF analysis into a FeatureSpec using the existing compiler."""
from __future__ import annotations

import re
from pathlib import Path

from .parser import DxfAnalysis, DxfImportError, Loop


def _safe_name(value: str, fallback: str = "dxf_part") -> str:
    name = re.sub(r"[^A-Za-z0-9_]", "_", value or "").strip("_")
    if not name or not re.match(r"^[A-Za-z_]", name):
        name = f"dxf_{name}" if name else fallback
    return name[:64]


def _loop_geometry(loop: Loop, loop_id: int) -> list[dict]:
    if loop.is_circle:
        return [
            {
                "kind": "circle",
                "center": [round(loop.center[0], 6), round(loop.center[1], 6)],
                "radius": round(float(loop.radius), 6),
            }
        ]
    geometry: list[dict] = []
    for segment in loop.segments:
        if segment.kind == "arc":
            if segment.mid is None:
                raise DxfImportError("DXF_ARC_INVALID", "Arc segment is missing its mid point.")
            geometry.append(
                {
                    "kind": "arc",
                    "start": [round(segment.start[0], 6), round(segment.start[1], 6)],
                    "mid": [round(segment.mid[0], 6), round(segment.mid[1], 6)],
                    "end": [round(segment.end[0], 6), round(segment.end[1], 6)],
                    "loop": loop_id,
                }
            )
        else:
            geometry.append(
                {
                    "kind": "line",
                    "start": [round(segment.start[0], 6), round(segment.start[1], 6)],
                    "end": [round(segment.end[0], 6), round(segment.end[1], 6)],
                    "loop": loop_id,
                }
            )
    return geometry


def build_feature_spec(
    analysis: DxfAnalysis,
    *,
    height: float,
    name: str | None = None,
) -> dict:
    """Build a prismatic FeatureSpec with the imported outer profile and holes."""
    height = float(height)
    if not (0 < height <= 100000):
        raise DxfImportError(
            "DXF_HEIGHT_INVALID",
            f"height must be in (0, 100000] mm, got {height}.",
        )
    xmin, xmax, ymin, ymax = analysis.bbox
    part_name = _safe_name(name or Path(analysis.path).stem)
    sketches = [
        {
            "name": "dxf_profile",
            "plane": "XY",
            "geometry": _loop_geometry(analysis.outer, 0),
        }
    ]
    hole_geometry: list[dict] = []
    for index, hole in enumerate(analysis.holes):
        hole_geometry.extend(_loop_geometry(hole, index))
    if hole_geometry:
        sketches.append(
            {
                "name": "dxf_holes",
                "plane": "XY",
                "geometry": hole_geometry,
            }
        )
    operations = [
        {"op": "pad", "sketch": "sketch:dxf_profile", "length": round(height, 6)},
    ]
    if hole_geometry:
        operations.append(
            {
                "op": "pocket",
                "sketch": "sketch:dxf_holes",
                "depth": round(height, 6),
                "through_all": True,
            }
        )
    return {
        "name": part_name,
        "type": "prismatic",
        "parameters": {
            "length": round(xmax - xmin, 6),
            "width": round(ymax - ymin, 6),
            "height": round(height, 6),
        },
        "base_plane": "XY",
        "sketches": sketches,
        "operations": operations,
        "output": part_name,
    }
