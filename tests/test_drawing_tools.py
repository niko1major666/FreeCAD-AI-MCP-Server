"""Phase 4 drawing tools against a fake bridge."""
from __future__ import annotations

import asyncio
import json

import pytest
from mcp.shared.exceptions import MCPError

from freecad_ai_mcp.bridge.protocol import GUI_REQUIRED, NOT_FOUND, BridgeError
from freecad_ai_mcp.server import create_server

DRAWING_TOOLS = {"drawing_create", "drawing_export", "drawing_inspect"}

SPEC = {
    "source": "Plate",
    "template": "A4_landscape",
    "views": [{"type": "front"}, {"type": "top"}, {"type": "right"}],
    "scale": "auto",
    "dimensions": "auto",
    "output": {"format": "pdf", "path": "D:/drawings/plate.pdf"},
}

GEOMETRY = {
    "document": {"name": "Plate", "label": "Plate", "active": "Plate", "object_count": 3},
    "source": {"name": "Plate", "label": "Plate", "type": "PartDesign::Body"},
    "bbox": {"x": [-50, 50], "y": [-30, 30], "z": [0, 12], "size": [100, 60, 12]},
    "size": [100, 60, 12],
    "warnings": [],
}


class FakeBridge:
    def __init__(self, geometry=None, result=None, geometry_error=None) -> None:
        self.calls = []
        self.geometry = dict(GEOMETRY if geometry is None else geometry)
        self.result = dict(result or {})
        self.geometry_error = geometry_error

    def status(self):
        return {"connected": True}

    def reload(self):
        pass

    def call(self, method, params=None):
        self.calls.append((method, params or {}))
        if method == "drawing.geometry":
            if self.geometry_error is not None:
                raise self.geometry_error
            return {"ok": True, **self.geometry}
        base = {
            "ok": True,
            "objects_created": ["Plate_Drawing"],
            "objects_modified": [],
            "warnings": [],
        }
        base.update(self.result)
        base["method"] = method
        return base


def _payload(result):
    return json.loads(result.content[0].text)


def test_phase_four_tools_registered():
    mcp = create_server(FakeBridge())
    names = {tool.name for tool in asyncio.run(mcp.list_tools())}
    assert DRAWING_TOOLS <= names


def test_drawing_tool_descriptions_document_contract():
    mcp = create_server(FakeBridge())
    tools = {tool.name: tool for tool in asyncio.run(mcp.list_tools())}
    for name in DRAWING_TOOLS:
        description = tools[name].description or ""
        for section in ("Input", "Preconditions", "Returns", "Typical failures"):
            assert section in description, (name, section)
        lowered = description.lower()
        assert "face6" not in lowered and "edge12" not in lowered
        assert "face_index" not in lowered and "edge_index" not in lowered


def test_drawing_create_inspects_bbox_then_forwards_payload():
    bridge = FakeBridge(
        result={
            "page": {"name": "Plate_Drawing", "label": "Plate Drawing", "scale": "2:1"},
            "views": [{"name": "Front", "label": "Front", "type": "front"}],
            "selected_scale": "2:1",
            "dimensioning": "partial",
            "dimensions_applied": ["front_length"],
            "features_uncovered": ["all_model_features"],
            "output": SPEC["output"],
        }
    )
    mcp = create_server(bridge)
    result = asyncio.run(mcp.call_tool("drawing_create", {"spec": SPEC}))
    assert result.is_error is False
    assert [call[0] for call in bridge.calls] == ["drawing.geometry", "drawing.create"]
    assert bridge.calls[0][1]["source"] == "Plate"

    sent = bridge.calls[1][1]["payload"]
    assert sent["template"] == "A4_landscape"
    assert sent["scale"] == "1:1"
    assert len(sent["views"]) == 3
    assert sent["views"][0]["direction"] == [0.0, -1.0, 0.0]
    assert sent["views"][1]["direction"] == [0.0, 0.0, 1.0]
    assert "Face" not in json.dumps(sent)
    payload = _payload(result)
    assert payload["next_actions"] == ["drawing_export", "drawing_inspect"]
    assert payload["data"]["dimensioning"] == "partial"
def test_drawing_create_dry_run_does_not_touch_bridge():
    bridge = FakeBridge()
    mcp = create_server(bridge)
    payload = _payload(asyncio.run(mcp.call_tool("drawing_create", {"spec": SPEC, "dry_run": True})))
    assert bridge.calls == []
    assert payload["data"]["dry_run"] is True
    assert payload["data"]["plan"]["selected_scale"] == "auto"
    assert any("GEOMETRY_UNAVAILABLE" in warning for warning in payload["warnings"])


def test_drawing_create_rejects_output_extension_before_bridge():
    bridge = FakeBridge()
    mcp = create_server(bridge)
    broken = dict(SPEC)
    broken["output"] = {"format": "pdf", "path": "D:/drawings/plate.svg"}
    with pytest.raises(MCPError) as excinfo:
        asyncio.run(mcp.call_tool("drawing_create", {"spec": broken}))
    assert excinfo.value.data["code"] == "DRAWING_OUTPUT_EXTENSION"
    assert bridge.calls == []


def test_drawing_create_maps_geometry_not_found():
    bridge = FakeBridge(geometry_error=BridgeError(NOT_FOUND, "source missing", {}))
    mcp = create_server(bridge)
    with pytest.raises(MCPError) as excinfo:
        asyncio.run(mcp.call_tool("drawing_create", {"spec": SPEC}))
    assert "source missing" in str(excinfo.value)
    assert excinfo.value.data["suggestion"]


def test_drawing_export_forwards_and_sets_next_actions():
    bridge = FakeBridge(result={"format": "pdf", "path": "D:/drawings/plate.pdf", "bytes": 12345})
    mcp = create_server(bridge)
    payload = _payload(
        asyncio.run(
            mcp.call_tool(
                "drawing_export",
                {"page": "Plate_Drawing", "format": "pdf", "path": "D:/drawings/plate.pdf"},
            )
        )
    )
    method, params = bridge.calls[0]
    assert method == "drawing.export"
    assert params["page"] == "Plate_Drawing"
    assert params["format"] == "pdf"
    assert params["document"] is None
    assert params["overwrite"] is False
    assert payload["next_actions"] == ["drawing_inspect"]


def test_drawing_export_gui_required_is_actionable():
    bridge = FakeBridge()
    original = bridge.call

    def call(method, params=None):
        if method == "drawing.export":
            raise BridgeError(GUI_REQUIRED, "GUI required", {})
        return original(method, params)

    bridge.call = call
    mcp = create_server(bridge)
    with pytest.raises(MCPError) as excinfo:
        asyncio.run(
            mcp.call_tool(
                "drawing_export",
                {"page": "Plate_Drawing", "format": "pdf", "path": "D:/drawings/plate.pdf"},
            )
        )
    assert "GUI" in excinfo.value.data["suggestion"]
    assert excinfo.value.data["retryable"] is False


def test_drawing_export_rejects_extension_mismatch():
    bridge = FakeBridge()
    mcp = create_server(bridge)
    with pytest.raises(MCPError) as excinfo:
        asyncio.run(
            mcp.call_tool(
                "drawing_export",
                {"page": "Plate_Drawing", "format": "pdf", "path": "D:/drawings/plate.svg"},
            )
        )
    assert excinfo.value.data["retryable"] is False
    assert bridge.calls == []


def test_drawing_inspect_forwards_optional_page():
    bridge = FakeBridge(result={"pages": [{"name": "Plate_Drawing", "views": []}]})
    mcp = create_server(bridge)
    payload = _payload(asyncio.run(mcp.call_tool("drawing_inspect", {"page": "Plate_Drawing"})))
    method, params = bridge.calls[0]
    assert method == "drawing.inspect"
    assert params == {"page": "Plate_Drawing", "document": None}
    assert payload["next_actions"] == ["drawing_create", "drawing_export"]

