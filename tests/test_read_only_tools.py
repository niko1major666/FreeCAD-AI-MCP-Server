"""Phase 1 read-only MCP tool tests with a fake bridge."""
from __future__ import annotations

import asyncio
import json

from freecad_ai_mcp.bridge.protocol import CONNECTION_FAILED, BridgeError
from freecad_ai_mcp.server import create_server


class FakeBridge:
    def __init__(self) -> None:
        self.calls = []

    def status(self):
        return {"connected": True, "backend": "headless", "port": 8766}

    def reload(self):
        self.calls.append(("reload", {}))

    def call(self, method, params=None):
        self.calls.append((method, params or {}))
        return {"ok": True, "method": method, "params": params or {}}


class ErrorBridge(FakeBridge):
    def call(self, method, params=None):
        raise BridgeError(CONNECTION_FAILED, "bridge down", {})


def _payload(result):
    return json.loads(result.content[0].text)


def test_phase1_tools_and_resources_registered():
    mcp = create_server(FakeBridge())
    tools = asyncio.run(mcp.list_tools())
    names = {tool.name for tool in tools}
    # Phase 1 read-only tools stay registered; Phase 2 adds model_* and Phase 3 assembly_*.
    assert {
        "bridge_ping",
        "bridge_status",
        "document_list",
        "document_inspect",
        "model_create",
        "model_inspect",
        "model_list",
    } <= names
    resources = asyncio.run(mcp.list_resources())
    uris = {str(resource.uri) for resource in resources}
    assert {
        "docs://architecture-prompt",
        "docs://bridge-contract",
        "schema://feature",
        "schema://assembly",
        "schema://drawing",
        "docs://drawing-import",
    } <= uris


def test_envelope_shape_and_next_actions():
    bridge = FakeBridge()
    mcp = create_server(bridge)
    payload = _payload(asyncio.run(mcp.call_tool("bridge_ping", {})))
    assert set(payload) == {
        "ok",
        "objects_created",
        "objects_modified",
        "warnings",
        "next_actions",
        "data",
    }
    assert payload["next_actions"] == ["bridge_status", "document_list"]
    assert payload["data"]["method"] == "bridge.ping"


def test_document_list_forwards():
    bridge = FakeBridge()
    mcp = create_server(bridge)
    result = asyncio.run(mcp.call_tool("document_list", {}))
    assert result.is_error is False
    payload = _payload(result)
    assert payload["data"]["method"] == "documents.list"
    assert payload["next_actions"] == ["document_inspect"]
    assert bridge.calls[0] == ("documents.list", {})


def test_document_inspect_forwards_optional_params():
    bridge = FakeBridge()
    mcp = create_server(bridge)
    result = asyncio.run(
        mcp.call_tool("document_inspect", {"document": "Phase1Sample", "include_shape": False})
    )
    assert result.is_error is False
    payload = _payload(result)
    method, params = bridge.calls[0]
    assert method == "documents.inspect"
    assert params["document"] == "Phase1Sample"
    assert params["include_shape"] is False
    assert payload["data"]["params"]["document"] == "Phase1Sample"


def test_bridge_tools_forward():
    bridge = FakeBridge()
    mcp = create_server(bridge)
    assert asyncio.run(mcp.call_tool("bridge_ping", {})).is_error is False
    assert asyncio.run(mcp.call_tool("bridge_status", {})).is_error is False
    assert [call[0] for call in bridge.calls] == ["bridge.ping", "bridge.status"]


def test_resources_readable():
    mcp = create_server(FakeBridge())
    contents = asyncio.run(mcp.read_resource("schema://feature"))
    assert contents
    assert "FeatureSpec" in contents[0].content


def test_packaged_resources_exist():
    from importlib import resources as importlib_resources

    root = importlib_resources.files("freecad_ai_mcp")
    for name in (
        "architecture_prompt.md",
        "bridge_contract.md",
        "feature_spec.md",
        "assembly_spec.md",
        "drawing_spec.md",
    ):
        assert root.joinpath("resources_data", name).is_file(), name


def test_error_mapping_includes_suggestion():
    import pytest
    from mcp.shared.exceptions import MCPError

    mcp = create_server(ErrorBridge())
    with pytest.raises(MCPError) as exc:
        asyncio.run(mcp.call_tool("bridge_ping", {}))
    assert "bridge down" in str(exc.value)
    assert exc.value.data["suggestion"]
    assert exc.value.data["retryable"] is True
