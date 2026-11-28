"""Phase 3 acceptance: placement-first assembly over real MCP stdio + headless FreeCAD.

Builds two prismatic parts with model_create, then exercises assembly_create,
assembly_inspect, assembly_solve, assembly_add_joint and assembly_list. Also
checks plane_coincident offset, invalid selectors and native-backend rejection.

    .\\.venv\\Scripts\\python.exe scripts\\acceptance_phase3.py

Expected final line: PHASE_3_ACCEPTANCE_OK
"""
from __future__ import annotations

import asyncio
import copy
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

try:
    sys.stdout.reconfigure(errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[1]
FREECAD_CMD = Path(os.environ.get("FREECAD_CMD", r"D:\freecad\bin\freecadcmd.exe"))

PLATE_SPEC = {
    "name": "Plate",
    "type": "prismatic",
    "parameters": {"length": 60, "width": 40, "height": 10},
    "base_plane": "XY",
    "sketches": [
        {
            "name": "plate_profile",
            "plane": "XY",
            "geometry": [{"kind": "rectangle", "center": [0, 0], "width": 60, "height": 40}],
        }
    ],
    "operations": [{"op": "pad", "sketch": "sketch:plate_profile", "length": 10}],
    "output": "Plate",
}

RISER_SPEC = {
    "name": "Riser",
    "type": "prismatic",
    "parameters": {"length": 20, "width": 20, "height": 30},
    "base_plane": "XY",
    "sketches": [
        {
            "name": "riser_profile",
            "plane": "XY",
            "geometry": [{"kind": "rectangle", "center": [0, 0], "width": 20, "height": 20}],
        }
    ],
    "operations": [{"op": "pad", "sketch": "sketch:riser_profile", "length": 30}],
    "output": "Riser",
}

FIXED_MATE = {
    "id": "seat",
    "type": "fixed",
    "a": "plate:topmost_planar_face",
    "b": "riser:bottommost_planar_face",
    "offset": 0.0,
}

PLANE_MATE = {
    "id": "seat",
    "type": "plane_coincident",
    "a": "plate:topmost_planar_face",
    "b": "riser:bottommost_planar_face",
    "offset": 5.0,
}


def assembly_spec(backend: str = "placement", mate: dict | None = None) -> dict:
    return {
        "name": "bracket_rig",
        "document": "Plate",
        "backend": backend,
        "parts": [
            {"ref": "plate", "source": "Plate", "grounded": True},
            {"ref": "riser", "source": "Riser"},
        ],
        "mates": [copy.deepcopy(mate or FIXED_MATE)],
    }
def _start_bridge(state_dir: Path, log_path: Path):
    env = os.environ.copy()
    env["FREECAD_MCP_STATE_DIR"] = str(state_dir)
    env.pop("FREECAD_MCP_OPEN", None)
    log = log_path.open("w", encoding="utf-8")
    process = subprocess.Popen(
        [str(FREECAD_CMD), "bridge/headless_bridge.py"],
        cwd=ROOT,
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
        text=True,
    )
    return process, log, env


def main() -> int:
    if not FREECAD_CMD.exists():
        print(f"SKIP: freecadcmd not found at {FREECAD_CMD}")
        return 0

    work = Path(tempfile.mkdtemp(prefix="freecad_mcp_phase3_"))
    state_dir = work / "state"
    state_dir.mkdir()
    log_path = work / "bridge.log"
    process, log, env = _start_bridge(state_dir, log_path)
    state_file = state_dir / "bridge.json"
    try:
        for _ in range(120):
            if state_file.exists() or process.poll() is not None:
                break
            time.sleep(0.5)
        if not state_file.exists():
            log.close()
            tail = log_path.read_text(encoding="utf-8", errors="replace")[-4000:]
            print("Bridge did not start. Log tail:\n" + tail)
            return 1

        server_env = env.copy()
        server_env["FREECAD_MCP_STATE_FILE"] = str(state_file)
        for name in ("FREECAD_MCP_BACKEND", "FREECAD_MCP_HOST", "FREECAD_MCP_PORT", "FREECAD_MCP_TOKEN"):
            server_env.pop(name, None)

        asyncio.run(_verify(server_env))
        return 0
    finally:
        process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
        try:
            log.close()
        except Exception:
            pass
        print(f"WORK_DIR {work}")


async def _call(session, name: str, arguments: dict | None = None):
    result = await session.call_tool(name, arguments or {})
    payload = json.loads(result.content[0].text)
    print(name, "->", json.dumps(payload, ensure_ascii=False)[:600])
    if getattr(result, "isError", False) or getattr(result, "is_error", False):
        raise RuntimeError(f"{name} failed: {payload}")
    return payload


async def _expect_error(session, name: str, arguments: dict):
    from mcp.shared.exceptions import MCPError

    try:
        result = await session.call_tool(name, arguments)
    except MCPError as exc:
        print(name, "negative-path ->", str(exc)[:240])
        return exc
    if not (getattr(result, "isError", False) or getattr(result, "is_error", False)):
        raise RuntimeError(f"{name} should have failed but returned success")
    print(name, "negative-path ->", result.content[0].text[:300])
    return None

async def _verify(server_env: dict) -> None:
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client

    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "freecad_ai_mcp"],
        env=server_env,
        cwd=str(ROOT),
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            names = {tool.name for tool in (await session.list_tools()).tools}
            expected = {
                "bridge_ping",
                "bridge_status",
                "document_list",
                "document_inspect",
                "model_create",
                "model_inspect",
                "model_list",
                "assembly_create",
                "assembly_add_joint",
                "assembly_solve",
                "assembly_inspect",
                "assembly_list",
            }
            assert expected <= names, names

            plate = await _call(session, "model_create", {"spec": PLATE_SPEC})
            assert plate["data"]["valid"] is True, plate["data"]
            riser = await _call(session, "model_create", {"spec": RISER_SPEC, "document": "Plate"})
            assert riser["data"]["document"]["name"] == "Plate", riser["data"]

            created = await _call(session, "assembly_create", {"spec": assembly_spec("auto")})
            data = created["data"]
            assert data["solver"] == {"status": "solved", "backend": "placement", "iterations": 0}, data["solver"]
            assert data["placements"]["riser"]["position"] == [0.0, 0.0, 10.0], data["placements"]
            assert "ASSEMBLY_BACKEND_PLACEMENT" in created["warnings"], created["warnings"]
            assert len(data["parts"]) == 2, data["parts"]
            assert len(data["joints"]) == 1, data["joints"]
            assert "Face" not in json.dumps(data), data

            inspected = await _call(
                session, "assembly_inspect", {"assembly": "bracket_rig", "document": "Plate"}
            )
            inspected_data = inspected["data"]
            assert len(inspected_data["parts"]) == 2, inspected_data["parts"]
            assert len(inspected_data["joints"]) == 1, inspected_data["joints"]
            joint = inspected_data["joints"][0]
            assert joint["a"]["part"] == "plate" and joint["b"]["part"] == "riser", joint
            assert "subelement" not in joint["a"] and "subelement" not in joint["b"], joint
            assert inspected_data["solver"]["backend"] == "placement", inspected_data["solver"]

            model = await _call(session, "model_inspect", {"object": "Riser", "document": "Plate"})
            bbox = model["data"]["model"]["shape"]["bbox"]
            assert abs(bbox["z"][0] - 10.0) < 1e-6 and abs(bbox["z"][1] - 40.0) < 1e-6, bbox

            solved = await _call(
                session,
                "assembly_solve",
                {"assembly": "bracket_rig", "document": "Plate", "store_prev": True},
            )
            solved_data = solved["data"]
            assert solved_data["solver"]["status"] == "solved", solved_data["solver"]
            assert solved_data["placements"]["riser"]["position"] == [0.0, 0.0, 10.0], solved_data
            assert solved_data["previous"]["riser"]["position"] == [0.0, 0.0, 10.0], solved_data

            added = await _call(
                session,
                "assembly_add_joint",
                {
                    "spec": assembly_spec("placement", PLANE_MATE),
                    "assembly": "bracket_rig",
                    "joint": "seat",
                    "document": "Plate",
                },
            )
            added_data = added["data"]
            assert added_data["joint"]["type"] == "plane_coincident", added_data["joint"]
            assert added_data["placements"]["riser"]["position"] == [0.0, 0.0, 15.0], added_data
            assert added_data["solver"]["status"] == "solved", added_data["solver"]

            inspected_plane = await _call(
                session, "assembly_inspect", {"assembly": "bracket_rig", "document": "Plate"}
            )
            plane_data = inspected_plane["data"]
            assert len(plane_data["joints"]) == 1, plane_data["joints"]
            assert plane_data["joints"][0]["type"] == "plane_coincident", plane_data["joints"]
            assert plane_data["parts"][1]["placement"]["position"] == [0.0, 0.0, 15.0], plane_data["parts"]

            model_plane = await _call(session, "model_inspect", {"object": "Riser", "document": "Plate"})
            bbox_plane = model_plane["data"]["model"]["shape"]["bbox"]
            assert abs(bbox_plane["z"][0] - 15.0) < 1e-6 and abs(bbox_plane["z"][1] - 45.0) < 1e-6, bbox_plane

            listed = await _call(session, "assembly_list", {"document": "Plate"})
            assemblies = {item["name"]: item for item in listed["data"]["assemblies"]}
            assert "bracket_rig" in assemblies, assemblies
            item = assemblies["bracket_rig"]
            assert set(item["parts"]) == {"plate", "riser"}, item
            assert item["joints"] == ["seat"], item
            assert item["backend"] == "placement", item

            broken = assembly_spec("placement")
            broken["mates"][0]["a"] = "plate:sideways_face"
            selector_error = await _expect_error(session, "assembly_create", {"spec": broken})
            assert selector_error is not None, "invalid selector did not raise MCPError"
            assert selector_error.data["code"] == "ASSEMBLY_SELECTOR_UNKNOWN_PORT", selector_error.data
            assert selector_error.data["retryable"] is False, selector_error.data
            assert "plate:topmost_planar_face" in selector_error.data["available_selectors"], selector_error.data

            native_error = await _expect_error(
                session,
                "assembly_create",
                {"spec": assembly_spec("native", {**FIXED_MATE, "offset": 5.0})},
            )
            assert native_error is not None, "native offset did not raise MCPError"
            assert native_error.data["code"] == "ASSEMBLY_NATIVE_UNSUPPORTED_MATE", native_error.data
            assert native_error.data["retryable"] is False, native_error.data

            print("PHASE_3_ACCEPTANCE_OK")


if __name__ == "__main__":
    sys.exit(main())

