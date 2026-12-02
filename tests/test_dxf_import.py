"""Phase 12 DXF import parser, FeatureSpec and MCP tool tests (no FreeCAD)."""
from __future__ import annotations

import asyncio
import json

import ezdxf
import pytest
from mcp.shared.exceptions import MCPError

from freecad_ai_mcp.compiler.plan import compile_spec
from freecad_ai_mcp.dxf_import import DxfImportError, analyze_dxf, build_feature_spec, build_feature_specs
from freecad_ai_mcp.server import create_server


def make_dxf(path, entities, *, units=4):
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = units
    msp = doc.modelspace()
    for kind, args, kwargs in entities:
        getattr(msp, kind)(*args, **kwargs)
    doc.saveas(path)
    return path


def plate(path, *, units=4):
    return make_dxf(
        path,
        [
            ("add_lwpolyline", ([(0, 0), (100, 0), (100, 60), (0, 60)],), {"close": True}),
            ("add_circle", ((30, 30), 5), {}),
            ("add_circle", ((70, 30), 5), {}),
        ],
        units=units,
    )


def test_analyze_rectangle_and_holes(tmp_path):
    analysis = analyze_dxf(plate(tmp_path / "plate.dxf"))
    assert analysis.units == "mm"
    assert analysis.unit_source == "header"
    assert analysis.bbox == (0.0, 100.0, 0.0, 60.0)
    assert len(analysis.holes) == 2
    assert analysis.outer.area == pytest.approx(6000.0)
    assert "<svg" in analysis.preview_svg
    assert analysis.to_dict()["hole_count"] == 2


def test_feature_spec_uses_line_and_circle_geometry(tmp_path):
    analysis = analyze_dxf(plate(tmp_path / "plate.dxf"))
    spec = build_feature_spec(analysis, height=10, name="dxf_plate")
    assert spec["parameters"] == {"length": 100.0, "width": 60.0, "height": 10.0}
    assert [item["kind"] for item in spec["sketches"][0]["geometry"]] == ["line", "line", "line", "line"]
    assert [item["kind"] for item in spec["sketches"][1]["geometry"]] == ["circle", "circle"]
    plan = compile_spec(spec)
    assert plan.roles["dxf_holes"] == "hole"
    assert plan.operations[0]["op"] == "pad"
    assert plan.operations[1]["through_all"] is True


def test_arc_slot_is_preserved(tmp_path):
    path = make_dxf(
        tmp_path / "slot.dxf",
        [
            ("add_lwpolyline", ([(0, 0), (100, 0), (100, 60), (0, 60)],), {"close": True}),
            ("add_line", ((30, 30), (50, 30)), {}),
            ("add_arc", ((50, 35), 5, 270, 90), {}),
            ("add_line", ((50, 40), (30, 40)), {}),
            ("add_arc", ((30, 35), 5, 90, 270), {}),
        ],
    )
    analysis = analyze_dxf(path)
    assert len(analysis.holes) == 1
    spec = build_feature_spec(analysis, height=10)
    kinds = [item["kind"] for item in spec["sketches"][1]["geometry"]]
    assert kinds == ["line", "arc", "line", "arc"]
    arc = spec["sketches"][1]["geometry"][1]
    assert arc["mid"] == [55.0, 35.0]
    compile_spec(spec)


def test_lwpolyline_bulge_becomes_arc(tmp_path):
    path = make_dxf(
        tmp_path / "bulge.dxf",
        [
            (
                "add_lwpolyline",
                (
                    [(0, 0, 0, 0, 0), (100, 0, 0, 0, 0), (100, 60, 0, 0, 0), (0, 60, 0, 0, 0)],
                ),
                {"format": "xyseb", "close": True},
            ),
            (
                "add_lwpolyline",
                (
                    [(30, 30, 0, 0, 0), (50, 30, 0, 0, 1), (50, 40, 0, 0, 0), (30, 40, 0, 0, 1)],
                ),
                {"format": "xyseb", "close": True},
            ),
        ],
    )
    analysis = analyze_dxf(path)
    spec = build_feature_spec(analysis, height=10)
    kinds = [item["kind"] for item in spec["sketches"][1]["geometry"]]
    assert kinds == ["line", "arc", "line", "arc"]
    compile_spec(spec)


def test_block_insert_is_expanded(tmp_path):
    path = tmp_path / "block.dxf"
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4
    block = doc.blocks.new("PLATE")
    block.add_lwpolyline([(0, 0), (40, 0), (40, 20), (0, 20)], close=True)
    doc.modelspace().add_blockref("PLATE", (0, 0))
    doc.saveas(path)
    analysis = analyze_dxf(path)
    assert analysis.bbox == (0.0, 40.0, 0.0, 20.0)
    assert analysis.outer.segments


def test_open_contour_is_actionable(tmp_path):
    path = make_dxf(tmp_path / "open.dxf", [("add_line", ((0, 0), (100, 0)), {})])
    with pytest.raises(DxfImportError) as exc:
        analyze_dxf(path)
    assert exc.value.code == "DXF_OPEN_PROFILE"


def test_multiple_outer_profiles_become_multiple_specs(tmp_path):
    path = make_dxf(
        tmp_path / "two.dxf",
        [
            ("add_lwpolyline", ([(0, 0), (10, 0), (10, 10), (0, 10)],), {"close": True}),
            ("add_lwpolyline", ([(20, 0), (30, 0), (30, 10), (20, 10)],), {"close": True}),
        ],
    )
    analysis = analyze_dxf(path)
    assert analysis.to_dict()["profile_count"] == 2
    assert len(analysis.profiles) == 2
    specs = build_feature_specs(analysis, heights=[10, 5])
    assert [spec["name"] for spec in specs] == ["two_01", "two_02"]
    assert [spec["parameters"]["height"] for spec in specs] == [10.0, 5.0]
    assert all(spec["operations"][0]["op"] == "pad" for spec in specs)
    for spec in specs:
        compile_spec(spec)
    with pytest.raises(DxfImportError) as exc:
        build_feature_specs(analysis, heights=[10])
    assert exc.value.code == "DXF_HEIGHTS_MISMATCH"


def test_units_are_scaled_to_mm(tmp_path):
    path = make_dxf(
        tmp_path / "inch.dxf",
        [("add_lwpolyline", ([(0, 0), (1, 0), (1, 1), (0, 1)],), {"close": True})],
        units=1,
    )
    analysis = analyze_dxf(path)
    assert analysis.units == "in"
    assert analysis.bbox == pytest.approx((0.0, 25.4, 0.0, 25.4))


def test_open_line_spec_is_rejected_by_compiler():
    from freecad_ai_mcp.compiler.plan import CompileError

    spec = {
        "name": "open_wire",
        "type": "prismatic",
        "parameters": {"length": 10, "width": 10, "height": 5},
        "sketches": [
            {
                "name": "dxf_profile",
                "geometry": [
                    {"kind": "line", "start": [0, 0], "end": [10, 0], "loop": 0},
                    {"kind": "line", "start": [10, 0], "end": [10, 10], "loop": 0},
                ],
            }
        ],
        "operations": [{"op": "pad", "sketch": "sketch:dxf_profile", "length": 5}],
        "output": "open_wire",
    }
    with pytest.raises(CompileError) as exc:
        compile_spec(spec)
    assert exc.value.code == "GEOMETRY_INFEASIBLE"
    assert any(item["code"] == "WIRE_NOT_CLOSED" for item in exc.value.details)


class FakeBridge:
    def __init__(self):
        self.calls = []

    def status(self):
        return {"connected": True}

    def reload(self):
        pass

    def call(self, method, params=None):
        self.calls.append((method, params or {}))
        return {
            "ok": True,
            "objects_created": ["dxf_plate"],
            "objects_modified": [],
            "warnings": [],
            "object": {"name": "dxf_plate"},
            "valid": True,
        }


def _payload(result):
    assert not result.is_error
    return json.loads(result.content[0].text)


def test_drawing_tools_dry_run_does_not_touch_bridge(tmp_path):
    path = plate(tmp_path / "plate.dxf")
    bridge = FakeBridge()
    mcp = create_server(bridge)
    payload = _payload(
        asyncio.run(mcp.call_tool("drawing_import", {"path": str(path), "height": 8, "dry_run": True}))
    )
    assert bridge.calls == []
    assert payload["data"]["dry_run"] is True
    assert payload["data"]["feature_spec"]["sketches"][0]["geometry"][0]["kind"] == "line"
    assert payload["data"]["payload"]["operations"][1]["through_all"] is True


def test_drawing_import_forwards_compiled_payload(tmp_path):
    path = plate(tmp_path / "plate.dxf")
    bridge = FakeBridge()
    mcp = create_server(bridge)
    payload = _payload(asyncio.run(mcp.call_tool("drawing_import", {"path": str(path), "height": 8})))
    assert bridge.calls[0][0] == "model.create"
    sent = bridge.calls[0][1]["payload"]
    assert sent["name"] == "plate"
    assert sent["parameters"]["height"] == 8.0
    assert payload["data"]["analysis"]["hole_count"] == 2
    assert payload["objects_created"] == ["dxf_plate"]


def test_drawing_import_all_profiles_calls_bridge_per_profile(tmp_path):
    path = make_dxf(
        tmp_path / "two.dxf",
        [
            ("add_lwpolyline", ([(0, 0), (10, 0), (10, 10), (0, 10)],), {"close": True}),
            ("add_lwpolyline", ([(20, 0), (30, 0), (30, 10), (20, 10)],), {"close": True}),
        ],
    )
    bridge = FakeBridge()
    mcp = create_server(bridge)
    payload = _payload(asyncio.run(mcp.call_tool("drawing_import", {"path": str(path), "height": 5})))
    assert len(bridge.calls) == 2
    assert [call[1]["payload"]["name"] for call in bridge.calls] == ["two_01", "two_02"]
    assert len(payload["data"]["feature_specs"]) == 2
    assert len(payload["data"]["objects"]) == 2


def test_drawing_import_forwards_per_profile_heights(tmp_path):
    path = make_dxf(
        tmp_path / "heights.dxf",
        [
            ("add_lwpolyline", ([(0, 0), (10, 0), (10, 10), (0, 10)],), {"close": True}),
            ("add_lwpolyline", ([(20, 0), (30, 0), (30, 10), (20, 10)],), {"close": True}),
        ],
    )
    bridge = FakeBridge()
    mcp = create_server(bridge)
    _payload(
        asyncio.run(
            mcp.call_tool("drawing_import", {"path": str(path), "heights": [10, 4]})
        )
    )
    assert [call[1]["payload"]["parameters"]["height"] for call in bridge.calls] == [10.0, 4.0]


def test_drawing_analyze_error_is_structured(tmp_path):
    bridge = FakeBridge()
    mcp = create_server(bridge)
    with pytest.raises(MCPError) as exc:
        asyncio.run(mcp.call_tool("drawing_analyze", {"path": str(tmp_path / "missing.dxf")}))
    assert exc.value.data["code"] == "DXF_NOT_FOUND"
    assert exc.value.data["retryable"] is False
