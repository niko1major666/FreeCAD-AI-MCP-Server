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


def _build_for_profile(
    analysis: DxfAnalysis,
    profile,
    *,
    height: float,
    part_name: str,
) -> dict:
    xmin, xmax, ymin, ymax = profile.outer.bbox
    sketches = [
        {
            "name": "dxf_profile",
            "plane": "XY",
            "geometry": _loop_geometry(profile.outer, 0),
        }
    ]
    hole_geometry: list[dict] = []
    for index, hole in enumerate(profile.holes):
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


def build_feature_specs(
    analysis: DxfAnalysis,
    *,
    height: float,
    name: str | None = None,
    profiles: str = "all",
) -> list[dict]:
    """Build one FeatureSpec per independent outer profile.

    ``profiles='all'`` imports every outer profile; ``'first'`` keeps the old
    single-body behavior. Names get ``_01`` suffixes when more than one profile
    is selected.
    """
    height = float(height)
    if not (0 < height <= 100000):
        raise DxfImportError(
            "DXF_HEIGHT_INVALID",
            f"height must be in (0, 100000] mm, got {height}.",
        )
    mode = str(profiles or "all").strip().lower()
    if mode not in {"all", "first"}:
        raise DxfImportError(
            "DXF_PROFILE_MODE_INVALID",
            f"profiles must be 'all' or 'first', got {profiles!r}.",
        )
    selected = analysis.profiles if mode == "all" else analysis.profiles[:1]
    base_name = _safe_name(name or Path(analysis.path).stem)
    specs = []
    for index, profile in enumerate(selected):
        if len(selected) == 1:
            part_name = base_name
        else:
            suffix = f"_{index + 1:02d}"
            part_name = (base_name[: 64 - len(suffix)] + suffix)
        specs.append(_build_for_profile(analysis, profile, height=height, part_name=part_name))
    return specs


def build_feature_spec(
    analysis: DxfAnalysis,
    *,
    height: float,
    name: str | None = None,
) -> dict:
    """Backward-compatible single-profile helper (first profile)."""
    return build_feature_specs(analysis, height=height, name=name, profiles="first")[0]
