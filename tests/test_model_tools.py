"""Phase 2 model tools against a fake bridge."""
from __future__ import annotations

import asyncio
import json

import pytest
from mcp.shared.exceptions import MCPError

from freecad_ai_mcp.server import create_server

SPEC = {
    "name": "mounting_plate",
    "type": "prismatic",
    "parameters": {"length": 100, "width": 60, "height": 12},
    "base_plane": "XY",
    "sketches": [
        {
            "name": "base_profile",
            "plane": "XY",
            "geometry": [{"kind": "rectangle", "center": [0, 0], "width": 100, "height": 60}],
        },
        {
            "name": "center_hole",
            "plane": "XY",
            "geometry": [{"kind": "circle", "center": [0, 0], "radius": 4.25}],
        },
    ],
    "operations": [
        {"op": "pad", "sketch": "sketch:base_profile", "length": 12},
        {"op": "pocket", "sketch": "sketch:center_hole", "depth": 12, "through_all": True},
    ],
}

PHASE1_TOOLS = {"bridge_ping", "bridge_status", "document_list", "document_inspect"}
PHASE2_TOOLS = {"model_create", "model_inspect", "model_list"}


class FakeBridge:
    def __init__(self, result=None) -> None:
        self.calls = []
        self.result = result or {}

    def status(self):
        return {"connected": True}

    def reload(self):
        pass

    def call(self, method, params=None):
        self.calls.append((method, params or {}))
        base = {"ok": True, "objects_created": ["mounting_plate"], "objects_modified": [], "warnings": []}
        base.update(self.result)
        return {**base, "method": method}


def _payload(result):
    return json.loads(result.content[0].text)


def test_phase_two_tools_registered():
    mcp = create_server(FakeBridge())
    names = {tool.name for tool in asyncio.run(mcp.list_tools())}
    # Phase 3 adds assembly_* tools; Phase 2 must stay registered as a subset.
    assert PHASE1_TOOLS | PHASE2_TOOLS <= names


def test_model_tool_descriptions_document_contract():
    mcp = create_server(FakeBridge())
    tools = {tool.name: tool for tool in asyncio.run(mcp.list_tools())}
    for name in PHASE2_TOOLS:
        description = tools[name].description or ""
        for section in ("Input", "Preconditions", "Returns", "Typical failures"):
            assert section in description, (name, section)
        lowered = description.lower()
        assert "face6" not in lowered and "edge12" not in lowered
        assert "face_index" not in lowered and "edge_index" not in lowered


def test_model_create_forwards_compiled_payload():
    bridge = FakeBridge()
    mcp = create_server(bridge)
    result = asyncio.run(mcp.call_tool("model_create", {"spec": SPEC}))
    assert result.is_error is False
    payload = _payload(result)
    method, params = bridge.calls[0]
    assert method == "model.create"
    sent = params["payload"]
    assert sent["name"] == "mounting_plate"
    assert [sketch["name"] for sketch in sent["sketches"]] == ["base_profile", "center_hole"]
    assert sent["operations"][1]["sketch"] == "center_hole"
    assert payload["objects_created"] == ["mounting_plate"]
    assert payload["next_actions"] == ["model_inspect"]
    assert payload["data"]["method"] == "model.create"


def test_model_create_dry_run_does_not_touch_the_bridge():
    bridge = FakeBridge()
    mcp = create_server(bridge)
    payload = _payload(asyncio.run(mcp.call_tool("model_create", {"spec": SPEC, "dry_run": True})))
    assert bridge.calls == []
    assert payload["data"]["dry_run"] is True
    assert payload["data"]["payload"]["operations"][0]["op"] == "pad"
    assert payload["objects_created"] == []


def test_model_create_reports_schema_error():
    bridge = FakeBridge()
    mcp = create_server(bridge)
    broken = dict(SPEC)
    broken["operations"] = [{"op": "pad", "sketch": "sketch:base_profile"}]
    with pytest.raises(MCPError) as exc:
        asyncio.run(mcp.call_tool("model_create", {"spec": broken}))
    assert exc.value.data["code"] == "SCHEMA_INVALID"
    assert exc.value.data["retryable"] is False
    assert exc.value.data["details"]
    assert bridge.calls == []


def test_model_create_reports_unknown_selector_with_alternatives():
    mcp = create_server(FakeBridge())
    broken = dict(SPEC)
    broken["operations"] = [{"op": "pad", "sketch": "sketch:ghost", "length": 12}]
    with pytest.raises(MCPError) as exc:
        asyncio.run(mcp.call_tool("model_create", {"spec": broken}))
    assert exc.value.data["code"] == "SELECTOR_NOT_FOUND"
    assert "sketch:base_profile" in exc.value.data["details"]["available_selectors"]


def test_model_create_forwards_document():
    bridge = FakeBridge()
    mcp = create_server(bridge)
    asyncio.run(mcp.call_tool("model_create", {"spec": SPEC, "document": "Model"}))
    assert bridge.calls[0][1]["payload"]["document"] == "Model"



def test_model_inspect_forwards_optional_params():
    bridge = FakeBridge(result={"model": {"name": "mounting_plate", "shape": {"valid": True}}})
    mcp = create_server(bridge)
    payload = _payload(
        asyncio.run(
            mcp.call_tool(
                "model_inspect", {"object": "mounting_plate", "document": "Model", "include_shape": False}
            )
        )
    )
    method, params = bridge.calls[0]
    assert method == "model.inspect"
    assert params == {"object": "mounting_plate", "document": "Model", "include_shape": False}
    assert payload["data"]["model"]["name"] == "mounting_plate"
    assert payload["next_actions"] == ["model_list", "model_create"]


def test_model_list_forwards_and_sets_next_actions():
    bridge = FakeBridge()
    mcp = create_server(bridge)
    payload = _payload(asyncio.run(mcp.call_tool("model_list", {})))
    assert bridge.calls[0][0] == "model.list"
    assert bridge.calls[0][1]["include_shape"] is False
    assert payload["next_actions"] == ["model_inspect"]
    assert set(payload) == {
        "ok",
        "objects_created",
        "objects_modified",
        "warnings",
        "next_actions",
        "data",
    }
