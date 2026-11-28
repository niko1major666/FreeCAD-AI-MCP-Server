"""Phase 6 acceptance: model_modify + PartDesign Body reuse over real MCP stdio.

    .\\.venv\\Scripts\\python.exe scripts\\acceptance_phase6.py

Expected final line: PHASE_6_ACCEPTANCE_OK
"""
from __future__ import annotations

import asyncio
import copy
import json
import math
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


def plate_spec(height: float = 12.0, diameter: float = 8.5) -> dict:
    return {
        "name": "plate",
        "type": "prismatic",
        "parameters": {"length": 100, "width": 60, "height": height},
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
                "geometry": [{"kind": "circle", "center": [0, 0], "radius": diameter / 2.0}],
                "constraints": [{"kind": "diameter", "geometry": 0, "value": diameter}],
            },
        ],
        "operations": [
            {"op": "pad", "sketch": "sketch:base_profile", "length": height},
            {
                "op": "pocket",
                "sketch": "sketch:center_hole",
                "depth": height,
                "through_all": True,
            },
        ],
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
            names = {tool.name for tool in (await session.list_tools()).tools}
            assert {"model_create", "model_modify", "model_inspect", "model_list"} <= names, names

            created = await call(session, "model_create", {"spec": plate_spec()})
            assert created["data"]["object"]["name"] == "plate", created
            inspected = await call(session, "model_inspect", {"object": "plate"})
            assert inspected["data"]["model"]["feature_spec"]["parameters"]["height"] == 12.0

            modified = await call(
                session,
                "model_modify",
                {
                    "object": "plate",
                    "patch": {"parameters": {"height": 20, "hole_diameter": 12}},
                },
            )
            data = modified["data"]
            assert data["valid"] is True, data
            assert data["reused"] is True, data
            assert data["object"]["name"] == "plate", data["object"]
            assert abs(data["shape"]["bbox"]["z"][0]) < 1e-6, data["shape"]
            assert abs(data["shape"]["bbox"]["z"][1] - 20.0) < 1e-6, data["shape"]
            expected = 100 * 60 * 20 - math.pi * 6 ** 2 * 20
            assert abs(data["shape"]["volume"] - expected) < 5, data["shape"]

            inspected = await call(session, "model_inspect", {"object": "plate"})
            spec = inspected["data"]["model"]["feature_spec"]
            assert spec["parameters"]["height"] == 20.0, spec
            assert spec["sketches"][1]["geometry"][0]["radius"] == 6.0, spec

            reused = await call(session, "model_create", {"spec": plate_spec(25, 12), "reuse": True})
            assert reused["data"]["reused"] is True, reused["data"]
            assert reused["data"]["object"]["name"] == "plate", reused["data"]["object"]
            assert abs(reused["data"]["shape"]["bbox"]["z"][1] - 25.0) < 1e-6, reused["data"]["shape"]

            riser = await call(session, "model_create", {"spec": RISER_SPEC})
            assert riser["data"]["object"]["name"] == "riser", riser["data"]
            assert abs(riser["data"]["shape"]["bbox"]["z"][1] - 30.0) < 1e-6, riser["data"]["shape"]

            listed = await call(session, "model_list", {})
            bodies = {
                obj["name"]
                for obj in listed["data"]["objects"]
                if obj.get("type") == "PartDesign::Body"
            }
            assert {"plate", "riser"} <= bodies, bodies

            riser_modified = await call(
                session,
                "model_modify",
                {"object": "riser", "patch": {"parameters": {"height": 40}}},
            )
            assert riser_modified["data"]["object"]["name"] == "riser", riser_modified["data"]
            assert abs(riser_modified["data"]["shape"]["bbox"]["z"][1] - 40.0) < 1e-6

            plate_again = await call(session, "model_inspect", {"object": "plate"})
            assert abs(plate_again["data"]["model"]["shape"]["bbox"]["z"][1] - 25.0) < 1e-6

            missing = await expect_error(
                session, "model_modify", {"object": "ghost", "patch": {"parameters": {"height": 1}}}
            )
            assert missing is not None, "unknown object should fail"
            assert getattr(missing, "code", None) == -32001 or "not found" in str(missing).lower(), missing

            immutable = await expect_error(
                session, "model_modify", {"object": "plate", "patch": {"name": "other"}}
            )
            assert immutable is not None and immutable.data["code"] == "PATCH_NAME_IMMUTABLE", immutable

            invalid = await expect_error(
                session,
                "model_modify",
                {"object": "plate", "patch": {"parameters": {"hole_diameter": -1}}},
            )
            assert invalid is not None and invalid.data["code"] == "PATCH_INVALID", invalid

            print("PHASE_6_ACCEPTANCE_OK")


def main() -> int:
    if not FREECAD_CMD.exists():
        print(f"SKIP: freecadcmd not found at {FREECAD_CMD}")
        return 0
    work = Path(tempfile.mkdtemp(prefix="freecad_mcp_phase6_"))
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

