"""MCP tool registration and argument forwarding tests."""
from __future__ import annotations

import asyncio

from freecad_ai_mcp.server import create_server


class FakeBridge:
    def __init__(self) -> None:
        self.calls = []

    def status(self):
        return {"connected": True, "host": "127.0.0.1", "port": 1234}

    def reload(self):
        self.calls.append(("reload", {}))

    def call(self, method, params=None):
        self.calls.append((method, params or {}))
        return {"method": method, "params": params or {}}


def test_tools_registered():
    mcp = create_server(FakeBridge())
    tools = asyncio.run(mcp.list_tools())
    names = {tool.name for tool in tools}
    assert len(names) == 45
    assert {
        "freecad_ping",
        "freecad_scene_summary",
        "freecad_sketch_add_geometry",
        "freecad_transaction_begin",
        "freecad_view_screenshot",
    } <= names


def test_tool_forwards_arguments():
    bridge = FakeBridge()
    mcp = create_server(bridge)
    result = asyncio.run(
        mcp.call_tool("freecad_primitive_create", {"kind": "box", "length": 12.0, "dry_run": True})
    )
    assert result.is_error is False
    method, params = bridge.calls[0]
    assert method == "primitive.create"
    assert params["kind"] == "box"
    assert params["length"] == 12.0
    assert params["dry_run"] is True
    assert params["document"] is None


def test_status_does_not_call_bridge():
    bridge = FakeBridge()
    mcp = create_server(bridge)
    result = asyncio.run(mcp.call_tool("freecad_status", {}))
    assert result.is_error is False
    assert bridge.calls == []
