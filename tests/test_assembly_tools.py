"""Phase 3B placement assembly tools against a fake bridge."""
from __future__ import annotations

import asyncio
import copy
import json

import pytest
from mcp.shared.exceptions import MCPError

from freecad_ai_mcp.server import create_server

ASSEMBLY_TOOLS = {
    "assembly_create",
    "assembly_add_joint",
    "assembly_solve",
    "assembly_inspect",
    "assembly_list",
}

SPEC = {
    "name": "bracket_rig",
    "backend": "placement",
    "parts": [
        {"ref": "plate", "source": "Plate", "grounded": True},
        {"ref": "riser", "source": "Riser"},
    ],
    "mates": [
        {
            "id": "seat",
            "type": "fixed",
            "a": "plate:topmost_planar_face",
            "b": "riser:bottommost_planar_face",
        }
    ],
}

GEOMETRY = {
    "plate": {
        "topmost_planar_face": {
            "origin": [0, 0, 10],
            "z": [0, 0, 1],
            "x": [1, 0, 0],
            "subelement": "Face6",
        }
    },
    "riser": {
        "bottommost_planar_face": {
            "origin": [0, 0, 0],
            "z": [0, 0, -1],
            "x": [1, 0, 0],
            "subelement": "Face5",
        }
    },
}

DETAILS = {
    "plate": {"source": "Plate", "placement": {"position": [0, 0, 0], "axis": [0, 0, 1], "angle_deg": 0}},
    "riser": {"source": "Riser", "placement": {"position": [0, 0, 0], "axis": [0, 0, 1], "angle_deg": 0}},
}


class FakeBridge:
    def __init__(self, geometry=None, details=None, geometry_warnings=None, result=None) -> None:
        self.calls = []
        self.geometry = copy.deepcopy(GEOMETRY if geometry is None else geometry)
        self.details = copy.deepcopy(DETAILS if details is None else details)
        self.geometry_warnings = list(geometry_warnings or [])
        self.result = dict(result or {})

    def status(self):
        return {"connected": True}

    def reload(self):
        pass

    def call(self, method, params=None):
        self.calls.append((method, params or {}))
        if method == "assembly.geometry":
            return {
                "ok": True,
                "parts": copy.deepcopy(self.geometry),
                "details": copy.deepcopy(self.details),
                "warnings": list(self.geometry_warnings),
            }
        base = {
            "ok": True,
            "objects_created": ["Assembly"],
            "objects_modified": ["Plate", "Riser"],
            "warnings": [],
        }
        base.update(self.result)
        base["method"] = method
        return base


def _payload(result):
    return json.loads(result.content[0].text)


def test_phase_three_assembly_tools_registered():
    mcp = create_server(FakeBridge())
    names = {tool.name for tool in asyncio.run(mcp.list_tools())}
    assert ASSEMBLY_TOOLS <= names


def test_assembly_tool_descriptions_document_contract():
    mcp = create_server(FakeBridge())
    tools = {tool.name: tool for tool in asyncio.run(mcp.list_tools())}
    for name in ASSEMBLY_TOOLS:
        description = tools[name].description or ""
        for section in ("Input", "Preconditions", "Returns", "Typical failures"):
            assert section in description, (name, section)
        lowered = description.lower()
        assert "face6" not in lowered and "edge12" not in lowered
        assert "face_index" not in lowered and "edge_index" not in lowered


def test_assembly_create_inspects_geometry_then_forwards_placements():
    bridge = FakeBridge(
        result={
            "assembly": {"name": "bracket_rig"},
            "placements": {"plate": {"position": [0, 0, 0]}, "riser": {"position": [0, 0, 10]}},
            "solver": {"status": "solved", "backend": "placement", "iterations": 0},
        }
    )
    mcp = create_server(bridge)
    result = asyncio.run(mcp.call_tool("assembly_create", {"spec": SPEC}))
    assert result.is_error is False
    assert [call[0] for call in bridge.calls] == ["assembly.geometry", "assembly.create"]

    _method, geometry_params = bridge.calls[0]
    requested = {part["ref"]: part["ports"] for part in geometry_params["parts"]}
    assert requested == {
        "plate": ["topmost_planar_face"],
        "riser": ["bottommost_planar_face"],
    }

    _method, create_params = bridge.calls[1]
    sent = create_params["payload"]
    assert sent["backend"] == "placement"
    assert sent["placements"]["riser"]["position"] == [0.0, 0.0, 10.0]
    # The bridge payload carries the compiler-resolved subelement evidence; the
    # public tool result below must not echo it (the real bridge sanitizes joints).
    assert sent["joints"][0]["a"]["subelement"] == "Face6"
    payload = _payload(result)
    assert payload["next_actions"] == ["assembly_inspect", "assembly_solve"]
    assert payload["data"]["solver"]["backend"] == "placement"
    assert "Face6" not in json.dumps(payload["data"])
def test_assembly_create_uses_current_grounded_placement():
    details = copy.deepcopy(DETAILS)
    details["plate"]["placement"] = {"position": [0, 0, 5], "axis": [0, 0, 1], "angle_deg": 0}
    bridge = FakeBridge(details=details)
    mcp = create_server(bridge)
    asyncio.run(mcp.call_tool("assembly_create", {"spec": SPEC}))
    sent = bridge.calls[1][1]["payload"]
    assert sent["placements"]["plate"]["position"] == [0.0, 0.0, 5.0]
    assert sent["placements"]["riser"]["position"] == [0.0, 0.0, 15.0]


def test_assembly_create_dry_run_does_not_touch_bridge():
    bridge = FakeBridge()
    mcp = create_server(bridge)
    payload = _payload(asyncio.run(mcp.call_tool("assembly_create", {"spec": SPEC, "dry_run": True})))
    assert bridge.calls == []
    assert payload["data"]["dry_run"] is True
    assert payload["data"]["payload"]["placements"]["riser"]["position"] == [0.0, 0.0, 0.0]
    assert any(warning.startswith("ASSEMBLY_GEOMETRY_UNAVAILABLE") for warning in payload["warnings"])


def test_assembly_create_rejects_unknown_selector_before_bridge():
    bridge = FakeBridge()
    mcp = create_server(bridge)
    broken = copy.deepcopy(SPEC)
    broken["mates"][0]["a"] = "plate:sideways_face"
    with pytest.raises(MCPError) as excinfo:
        asyncio.run(mcp.call_tool("assembly_create", {"spec": broken}))
    assert excinfo.value.data["code"] == "ASSEMBLY_SELECTOR_UNKNOWN_PORT"
    assert excinfo.value.data["retryable"] is False
    assert bridge.calls == []


def test_assembly_create_merges_geometry_and_bridge_warnings():
    bridge = FakeBridge(
        geometry_warnings=["GEOMETRY_PORT_MISSING:riser:bottommost_planar_face"],
        result={"warnings": ["ASSEMBLY_BACKEND_PLACEMENT"]},
    )
    mcp = create_server(bridge)
    payload = _payload(asyncio.run(mcp.call_tool("assembly_create", {"spec": SPEC})))
    assert "GEOMETRY_PORT_MISSING:riser:bottommost_planar_face" in payload["warnings"]
    assert "ASSEMBLY_BACKEND_PLACEMENT" in payload["warnings"]


def test_assembly_create_reports_bridge_failure():
    bridge = FakeBridge(result={"ok": False})
    mcp = create_server(bridge)
    with pytest.raises(MCPError) as excinfo:
        asyncio.run(mcp.call_tool("assembly_create", {"spec": SPEC}))
    assert excinfo.value.data["retryable"] is True

def test_assembly_add_joint_forwards_selected_joint_and_placements():
    bridge = FakeBridge(result={"joint": {"name": "seat", "type": "fixed"}})
    mcp = create_server(bridge)
    payload = _payload(asyncio.run(mcp.call_tool("assembly_add_joint", {"spec": SPEC, "joint": "seat"})))
    assert [call[0] for call in bridge.calls] == ["assembly.geometry", "assembly.add_joint"]
    method, params = bridge.calls[1]
    assert method == "assembly.add_joint"
    assert params["assembly"] == "bracket_rig"
    assert params["joint"]["name"] == "seat"
    assert params["placements"]["riser"]["position"] == [0.0, 0.0, 10.0]
    assert {part["ref"] for part in params["parts"]} == {"plate", "riser"}
    assert payload["next_actions"] == ["assembly_solve", "assembly_inspect"]
    assert payload["data"]["joint"]["name"] == "seat"


def test_assembly_add_joint_unknown_name_lists_available_joints():
    bridge = FakeBridge()
    mcp = create_server(bridge)
    with pytest.raises(MCPError) as excinfo:
        asyncio.run(mcp.call_tool("assembly_add_joint", {"spec": SPEC, "joint": "ghost"}))
    assert excinfo.value.data["available_joints"] == ["seat"]
    assert [call[0] for call in bridge.calls] == ["assembly.geometry"]


def test_assembly_solve_inspect_and_list_forward():
    bridge = FakeBridge(result={"solver": {"status": "solved", "backend": "placement", "iterations": 0}})
    mcp = create_server(bridge)

    solve_payload = _payload(
        asyncio.run(
            mcp.call_tool(
                "assembly_solve",
                {"assembly": "bracket_rig", "document": "Model", "store_prev": True},
            )
        )
    )
    method, params = bridge.calls[-1]
    assert method == "assembly.solve"
    assert params == {"assembly": "bracket_rig", "document": "Model", "store_prev": True}
    assert solve_payload["next_actions"] == ["assembly_inspect"]

    inspect_payload = _payload(
        asyncio.run(mcp.call_tool("assembly_inspect", {"assembly": "bracket_rig"}))
    )
    method, params = bridge.calls[-1]
    assert method == "assembly.inspect"
    assert params == {"assembly": "bracket_rig", "document": None}
    assert inspect_payload["next_actions"] == ["assembly_list", "assembly_add_joint"]

    list_payload = _payload(asyncio.run(mcp.call_tool("assembly_list", {})))
    method, params = bridge.calls[-1]
    assert method == "assembly.list"
    assert params == {"document": None}
    assert list_payload["next_actions"] == ["assembly_inspect"]

