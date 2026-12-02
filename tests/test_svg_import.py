"""Phase 15 SVG vector import tests (no FreeCAD)."""
from __future__ import annotations

import asyncio
import json

import pytest
from mcp.shared.exceptions import MCPError

from freecad_ai_mcp.compiler.plan import compile_spec
from freecad_ai_mcp.dxf_import import DxfImportError, build_feature_spec
from freecad_ai_mcp.server import create_server
from freecad_ai_mcp.svg_import import analyze_svg

SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="60mm" viewBox="0 0 100 60">
  <path id="outline" d="M0 0 L100 0 L100 60 L0 60 Z" fill="none" stroke="black"/>
  <path id="hole" d="M30 30 A5 5 0 1 1 30.001 30 Z" fill="none" stroke="black"/>
</svg>
"""


def write_svg(tmp_path, body: str = SVG):
    path = tmp_path / "plate.svg"
    path.write_text(body, encoding="utf-8")
    return path


def test_svg_outer_and_circle_hole(tmp_path):
    path = write_svg(tmp_path)
    analysis = analyze_svg(path)
    assert analysis.units == "mm"
    assert len(analysis.profiles) == 1
    assert len(analysis.holes) == 1
    xmin, xmax, ymin, ymax = analysis.bbox
    assert abs((xmax - xmin) - 100) < 0.01
    assert abs((ymax - ymin) - 60) < 0.01
    spec = build_feature_spec(analysis, height=10)
    assert [item["kind"] for item in spec["sketches"][0]["geometry"]] == ["line", "line", "line", "line"]
    assert spec["sketches"][1]["geometry"][0]["kind"] == "circle"
    compile_spec(spec)


def test_svg_layer_filter_by_path_id(tmp_path):
    path = write_svg(tmp_path)
    outer = analyze_svg(path, layer="outline")
    assert len(outer.profiles) == 1
    assert len(outer.holes) == 0
    with pytest.raises(DxfImportError) as exc:
        analyze_svg(path, layer="missing")
    assert exc.value.code == "SVG_LAYER_NOT_FOUND"


def test_svg_open_path_only_is_actionable(tmp_path):
    path = write_svg(
        tmp_path,
        '<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="60mm" viewBox="0 0 100 60">'
        '<path d="M0 0 L100 0 L100 60" fill="none" stroke="black"/></svg>',
    )
    with pytest.raises(DxfImportError) as exc:
        analyze_svg(path)
    assert exc.value.code == "SVG_NO_CLOSED_PROFILE"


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


def test_svg_import_dry_run(tmp_path):
    path = write_svg(tmp_path)
    bridge = FakeBridge()
    mcp = create_server(bridge)
    payload = _payload(
        asyncio.run(mcp.call_tool("drawing_import", {"path": str(path), "height": 8, "dry_run": True}))
    )
    assert bridge.calls == []
    assert payload["data"]["feature_specs"][0]["parameters"]["height"] == 8.0


def test_unknown_vector_extension_is_actionable(tmp_path):
    path = tmp_path / "drawing.xyz"
    path.write_bytes(b"not a drawing")
    mcp = create_server(FakeBridge())
    with pytest.raises(MCPError) as exc:
        asyncio.run(mcp.call_tool("drawing_analyze", {"path": str(path)}))
    assert exc.value.data["code"] == "VECTOR_FORMAT_UNSUPPORTED"
