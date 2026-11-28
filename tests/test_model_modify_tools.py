"""Phase 6 model_modify / reuse tools against a fake bridge."""
from __future__ import annotations

import asyncio
import json

import pytest
from mcp.shared.exceptions import MCPError

from freecad_ai_mcp.server import create_server

SPEC = {
    "name": "plate",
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
            "constraints": [{"kind": "diameter", "geometry": 0, "value": 8.5}],
        },
    ],
    "operations": [
        {"op": "pad", "sketch": "sketch:base_profile", "length": 12},
        {"op": "pocket", "sketch": "sketch:center_hole", "depth": 12, "through_all": True},
    ],
    "output": "plate",
}


class FakeBridge:
    def __init__(self, spec=SPEC, modify_result=None) -> None:
        self.calls = []
        self.spec = spec
        self.modify_result = dict(modify_result or {})

    def status(self):
        return {"connected": True}

    def reload(self):
        pass

    def call(self, method, params=None):
        self.calls.append((method, params or {}))
        if method == "model.spec":
            base = {"ok": True, "spec": self.spec, "objects_created": [], "objects_modified": []}
        elif method == "model.modify":
            base = {
                "ok": True,
                "object": {"name": params.get("object")},
                "valid": True,
                "shape": {"valid": True, "faces": 7},
                "objects_created": ["base_profile"],
                "objects_modified": [params.get("object")],
                "warnings": [],
            }
            base.update(self.modify_result)
        else:
            base = {"ok": True, "objects_created": ["plate"], "objects_modified": [], "warnings": []}
        base["method"] = method
        return base


def _payload(result):
    return json.loads(result.content[0].text)


def test_model_modify_tool_registered():
    mcp = create_server(FakeBridge())
    names = {tool.name for tool in asyncio.run(mcp.list_tools())}
    assert "model_modify" in names
    assert "model_create" in names


def test_model_modify_tool_description_documents_contract():
    mcp = create_server(FakeBridge())
    tools = {tool.name: tool for tool in asyncio.run(mcp.list_tools())}
    description = tools["model_modify"].description or ""
    for section in ("Input", "Preconditions", "Returns", "Typical failures"):
        assert section in description, section
    assert "feature_spec" in description
    assert "face6" not in description.lower()


def test_model_create_reuse_forwards_flag():
    bridge = FakeBridge()
    mcp = create_server(bridge)
    asyncio.run(mcp.call_tool("model_create", {"spec": SPEC, "reuse": True}))
    method, params = bridge.calls[0]
    assert method == "model.create"
    assert params["payload"]["reuse"] is True


def test_model_modify_fetches_spec_and_rebuilds():
    bridge = FakeBridge()
    mcp = create_server(bridge)
    result = asyncio.run(
        mcp.call_tool(
            "model_modify",
            {"object": "plate", "patch": {"parameters": {"height": 20, "hole_diameter": 10}}},
        )
    )
    assert [call[0] for call in bridge.calls] == ["model.spec", "model.modify"]
    _method, spec_params = bridge.calls[0]
    assert spec_params["object"] == "plate"
    _method, modify_params = bridge.calls[1]
    assert modify_params["object"] == "plate"
    sent = modify_params["payload"]
    assert sent["operations"][0]["length"] == 20.0
    assert sent["sketches"][1]["geometry"][0]["radius"] == 5.0
    assert sent["spec"]["parameters"]["height"] == 20.0
    payload = _payload(result)
    assert payload["next_actions"] == ["model_inspect", "assembly_solve", "drawing_create"]
    assert payload["data"]["valid"] is True


def test_model_modify_dry_run_does_not_rebuild():
    bridge = FakeBridge()
    mcp = create_server(bridge)
    payload = _payload(
        asyncio.run(
            mcp.call_tool(
                "model_modify",
                {"object": "plate", "patch": {"parameters": {"height": 20}}, "dry_run": True},
            )
        )
    )
    assert [call[0] for call in bridge.calls] == ["model.spec"]
    assert payload["data"]["dry_run"] is True
    assert payload["data"]["plan"]["operations"][0]["length"] == 20.0


def test_model_modify_missing_stored_spec_is_actionable():
    bridge = FakeBridge(spec=None)
    mcp = create_server(bridge)
    with pytest.raises(MCPError) as excinfo:
        asyncio.run(mcp.call_tool("model_modify", {"object": "plate", "patch": {}}))
    assert excinfo.value.data["code"] == "SPEC_NOT_FOUND"
    assert excinfo.value.data["suggestion"]
    assert [call[0] for call in bridge.calls] == ["model.spec"]


def test_model_modify_rejects_immutable_name_before_rebuild():
    bridge = FakeBridge()
    mcp = create_server(bridge)
    with pytest.raises(MCPError) as excinfo:
        asyncio.run(mcp.call_tool("model_modify", {"object": "plate", "patch": {"name": "other"}}))
    assert excinfo.value.data["code"] == "PATCH_NAME_IMMUTABLE"
    assert [call[0] for call in bridge.calls] == ["model.spec"]
