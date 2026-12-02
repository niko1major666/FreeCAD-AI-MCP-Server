"""Phase 19 raster silhouette import tests (no FreeCAD)."""
from __future__ import annotations

import asyncio
import json

import pytest
from mcp.shared.exceptions import MCPError
from PIL import Image, ImageDraw

from freecad_ai_mcp.compiler.plan import compile_spec
from freecad_ai_mcp.dxf_import import DxfImportError, build_feature_spec
from freecad_ai_mcp.image_import import analyze_image
from freecad_ai_mcp.server import create_server


def make_png(path):
    image = Image.new("L", (120, 80), 255)
    draw = ImageDraw.Draw(image)
    draw.rectangle((10, 10, 110, 70), fill=0)
    draw.ellipse((40, 25, 60, 45), fill=255)
    image.save(path)
    return path


def test_image_silhouette_with_hole(tmp_path):
    path = make_png(tmp_path / "plate.png")
    analysis = analyze_image(path, pixels_per_mm=10)
    assert analysis.units == "mm"
    assert len(analysis.profiles) == 1
    assert len(analysis.holes) == 1
    assert abs(analysis.bbox[1] - analysis.bbox[0] - 10) < 0.01
    assert abs(analysis.bbox[3] - analysis.bbox[2] - 6) < 0.01
    spec = build_feature_spec(analysis, height=10)
    compile_spec(spec)


def test_image_line_mode_with_stroke_hole(tmp_path):
    path = tmp_path / "line.png"
    image = Image.new("L", (120, 80), 255)
    draw = ImageDraw.Draw(image)
    draw.rectangle((10, 10, 110, 70), outline=0, width=2)
    draw.ellipse((40, 25, 60, 45), outline=0, width=2)
    image.save(path)
    analysis = analyze_image(path, pixels_per_mm=10, mode="line")
    assert len(analysis.profiles) == 1
    assert len(analysis.holes) == 1
    assert abs(analysis.bbox[1] - analysis.bbox[0] - 10) < 0.1
    assert abs(analysis.bbox[3] - analysis.bbox[2] - 6) < 0.1
    compile_spec(build_feature_spec(analysis, height=10))


def test_image_line_mode_gap_close_repairs_broken_frame(tmp_path):
    path = tmp_path / "broken.png"
    image = Image.new("L", (120, 80), 255)
    draw = ImageDraw.Draw(image)
    draw.line([(10, 10), (45, 10)], fill=0, width=2)
    draw.line([(57, 10), (110, 10)], fill=0, width=2)
    draw.line([(110, 10), (110, 70)], fill=0, width=2)
    draw.line([(110, 70), (10, 70)], fill=0, width=2)
    draw.line([(10, 70), (10, 10)], fill=0, width=2)
    draw.ellipse((40, 25, 60, 45), outline=0, width=2)
    image.save(path)
    analysis = analyze_image(path, pixels_per_mm=10, mode="line", gap_close=6)
    assert len(analysis.profiles) == 1
    assert len(analysis.holes) == 1
    assert abs(analysis.bbox[1] - analysis.bbox[0] - 10) < 0.3


def test_image_scale_is_required_and_blank_is_actionable(tmp_path):
    path = make_png(tmp_path / "plate.png")
    with pytest.raises(DxfImportError) as exc:
        analyze_image(path)
    assert exc.value.code == "IMAGE_PIXELS_PER_MM_INVALID"

    blank = tmp_path / "blank.png"
    Image.new("L", (40, 30), 255).save(blank)
    with pytest.raises(DxfImportError) as exc:
        analyze_image(blank, pixels_per_mm=10)
    assert exc.value.code == "IMAGE_NO_CONTOUR"


class FakeBridge:
    def __init__(self):
        self.calls = []

    def status(self):
        return {"connected": True}

    def reload(self):
        pass

    def call(self, method, params=None):
        self.calls.append((method, params or {}))
        return {"ok": True, "objects_created": ["plate"], "objects_modified": [], "warnings": [], "object": {"name": "plate"}}


def _payload(result):
    assert not result.is_error
    return json.loads(result.content[0].text)


def test_image_import_dry_run(tmp_path):
    path = make_png(tmp_path / "plate.png")
    bridge = FakeBridge()
    mcp = create_server(bridge)
    payload = _payload(
        asyncio.run(
            mcp.call_tool(
                "drawing_import",
                {"path": str(path), "pixels_per_mm": 10, "height": 8, "dry_run": True},
            )
        )
    )
    assert bridge.calls == []
    assert payload["data"]["feature_specs"][0]["parameters"]["height"] == 8.0
