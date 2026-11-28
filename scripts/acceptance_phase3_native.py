"""Phase 3.5 acceptance: native Assembly joints over real MCP stdio.

    .\\.venv\\Scripts\\python.exe scripts\\acceptance_phase3_native.py

Expected final line: PHASE_3_5_ACCEPTANCE_OK
"""
from __future__ import annotations

import asyncio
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
    "name": "plate",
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
    "output": "plate",
}

RISER_SPEC = {
    "name": "riser",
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
    "output": "riser",
}


def native_spec(**overrides):
    data = {
        "name": "native_rig",
        "document": "plate",
        "backend": "native",
        "parts": [
            {"ref": "plate", "source": "plate", "grounded": True},
            {"ref": "riser", "source": "riser"},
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
    data.update(overrides)
    return data


def start_bridge(state_dir: Path, log_path: Path):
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
    return process, log, env, state_dir / "bridge.json"


def wait_state(process, state_file: Path):
    for _ in range(160):
        if state_file.exists() or process.poll() is not None:
            break
        time.sleep(0.5)
    if not state_file.exists():
        return None
    try:
        return json.loads(state_file.read_text(encoding="utf-8"))
    except Exception:
        return None


def server_env(env: dict, state_file: Path) -> dict:
    result = env.copy()
    result["FREECAD_MCP_STATE_FILE"] = str(state_file)
    for name in ("FREECAD_MCP_BACKEND", "FREECAD_MCP_HOST", "FREECAD_MCP_PORT", "FREECAD_MCP_TOKEN"):
        result.pop(name, None)
    return result


async def call(session, name: str, arguments: dict | None = None):
    result = await session.call_tool(name, arguments or {})
    payload = json.loads(result.content[0].text)
    print(name, "->", json.dumps(payload, ensure_ascii=False)[:600])
    if getattr(result, "isError", False) or getattr(result, "is_error", False):
        raise RuntimeError(f"{name} failed: {payload}")
    return payload


async def expect_error(session, name: str, arguments: dict):
    from mcp.shared.exceptions import MCPError

    try:
        result = await session.call_tool(name, arguments)
    except MCPError as exc:
        print(name, "negative-path ->", str(exc)[:220])
        return exc
    if not (getattr(result, "isError", False) or getattr(result, "is_error", False)):
        raise RuntimeError(f"{name} should have failed but returned success")
    print(name, "negative-path ->", result.content[0].text[:240])
    return None
async def verify(server_env: dict) -> None:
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
            plate = await call(session, "model_create", {"spec": PLATE_SPEC})
            assert plate["data"]["valid"] is True, plate["data"]
            riser = await call(
                session, "model_create", {"spec": RISER_SPEC, "document": "plate"}
            )
            assert riser["data"]["valid"] is True, riser["data"]
            assert riser["data"]["shape"]["bbox"]["z"][1] == 30.0, riser["data"]["shape"]

            created = await call(session, "assembly_create", {"spec": native_spec()})
            data = created["data"]
            assert data["backend"] == "native", data
            assert data["solver"]["backend"] == "native", data["solver"]
            assert data["solver"]["status"] == "solved", data["solver"]
            assert "riser" in data["native"]["moved"], data["native"]
            moved = data["native"]["moved"]["riser"]
            assert moved["before"]["position"] == [0.0, 0.0, 0.0], moved
            assert abs(data["placements"]["riser"]["position"][2] - 10.0) < 1e-6, data["placements"]
            assert any(name.startswith("Ground_") for name in created["objects_created"]), created["objects_created"]
            assert any("seat" in name for name in created["objects_created"]), created["objects_created"]

            inspected = await call(
                session, "assembly_inspect", {"assembly": "native_rig", "document": "plate"}
            )
            inspected_data = inspected["data"]
            assert inspected_data["backend"] == "native", inspected_data
            assert len(inspected_data["parts"]) == 2, inspected_data["parts"]
            assert len(inspected_data["joints"]) == 1, inspected_data["joints"]
            assert inspected_data["solver"]["backend"] == "native", inspected_data["solver"]

            solved = await call(
                session,
                "assembly_solve",
                {"assembly": "native_rig", "document": "plate", "store_prev": True},
            )
            solved_data = solved["data"]
            assert solved_data["backend"] == "native", solved_data
            assert solved_data["solver"]["status"] == "solved", solved_data["solver"]
            assert solved_data["native"]["solver_code"] == 0, solved_data
            assert abs(solved_data["placements"]["riser"]["position"][2] - 10.0) < 1e-6, solved_data
            assert solved_data["previous"]["riser"] == solved_data["placements"]["riser"], solved_data

            added = await call(
                session,
                "assembly_add_joint",
                {
                    "spec": native_spec(),
                    "assembly": "native_rig",
                    "joint": "seat",
                    "document": "plate",
                },
            )
            added_data = added["data"]
            assert added_data["backend"] == "native", added_data
            assert added_data["solver"]["status"] == "solved", added_data["solver"]
            assert added_data["native"]["solver_code"] == 0, added_data
            assert added["objects_created"].count("seat") == 1, added["objects_created"]

            offset_error = await expect_error(
                session,
                "assembly_create",
                {
                    "spec": native_spec(
                        name="offset_rig",
                        mates=[
                            {
                                "id": "seat",
                                "type": "fixed",
                                "a": "plate:topmost_planar_face",
                                "b": "riser:bottommost_planar_face",
                                "offset": 5.0,
                            }
                        ],
                    )
                },
            )
            assert offset_error is not None and offset_error.data["code"] == "ASSEMBLY_NATIVE_UNSUPPORTED_MATE", offset_error

            ungrounded = native_spec(
                name="no_ground",
                parts=[
                    {"ref": "plate", "source": "plate", "grounded": False},
                    {"ref": "riser", "source": "riser"},
                ],
            )
            ground_error = await expect_error(
                session, "assembly_create", {"spec": ungrounded}
            )
            assert ground_error is not None and ground_error.data["code"] == "ASSEMBLY_NATIVE_GROUND_REQUIRED", ground_error

            axial = native_spec(
                name="axial_rig",
                mates=[
                    {
                        "id": "seat",
                        "type": "axial",
                        "a": "plate:topmost_planar_face",
                        "b": "riser:bottommost_planar_face",
                    }
                ],
            )
            axial_error = await expect_error(session, "assembly_create", {"spec": axial})
            assert axial_error is not None and axial_error.data["code"] == "ASSEMBLY_NATIVE_UNSUPPORTED_MATE", axial_error

            print("PHASE_3_5_ACCEPTANCE_OK")


def main() -> int:
    if not FREECAD_CMD.exists():
        print(f"SKIP: freecadcmd not found at {FREECAD_CMD}")
        return 0
    work = Path(tempfile.mkdtemp(prefix="freecad_mcp_phase3_native_"))
    state_dir = work / "state"
    state_dir.mkdir()
    process, log, env, state_file = start_bridge(state_dir, work / "bridge.log")
    try:
        state = wait_state(process, state_file)
        if state is None:
            log.close()
            tail = (work / "bridge.log").read_text(encoding="utf-8", errors="replace")[-4000:]
            print("Bridge did not start. Log tail:\n" + tail)
            return 1
        asyncio.run(verify(server_env(env, state_file)))
        print(f"WORK_DIR {work}")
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


if __name__ == "__main__":
    sys.exit(main())

