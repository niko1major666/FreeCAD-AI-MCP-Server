"""Phase 7 acceptance: revolved + boolean FeatureSpec over real MCP stdio.

    .\\.venv\\Scripts\\python.exe scripts\\acceptance_phase7.py

Expected final line: PHASE_7_ACCEPTANCE_OK
"""
from __future__ import annotations

import asyncio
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


def block_spec(name: str, size: float) -> dict:
    return {
        "name": name,
        "type": "prismatic",
        "parameters": {"length": size, "width": size, "height": size},
        "base_plane": "XY",
        "sketches": [
            {
                "name": f"{name}_profile",
                "plane": "XY",
                "geometry": [{"kind": "rectangle", "center": [0, 0], "width": size, "height": size}],
            }
        ],
        "operations": [{"op": "pad", "sketch": f"sketch:{name}_profile", "length": size}],
        "output": name,
    }


REVOLVED = {
    "name": "bushing",
    "type": "revolved",
    "parameters": {"length": 20, "outer_diameter": 24, "inner_diameter": 16},
    "base_plane": "XY",
    "sketches": [
        {
            "name": "profile",
            "plane": "XY",
            "geometry": [{"kind": "rectangle", "center": [10, 0], "width": 4, "height": 20}],
        }
    ],
    "operations": [
        {"op": "revolve", "sketch": "sketch:profile", "angle": 360, "axis": "V_Axis"}
    ],
    "output": "bushing",
}


def boolean_spec(name: str, op: str) -> dict:
    if op == "cut":
        operations = [{"op": "cut", "base": "block_a", "tools": ["block_b"]}]
    else:
        operations = [{"op": op, "objects": ["block_a", "block_b"]}]
    return {
        "name": name,
        "type": "boolean",
        "parameters": {},
        "operations": operations,
        "output": name,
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
            assert {"model_create", "model_inspect", "model_list"} <= names, names

            block_a = await call(session, "model_create", {"spec": block_spec("block_a", 20)})
            assert block_a["data"]["valid"] is True, block_a["data"]
            block_b = await call(
                session, "model_create", {"spec": block_spec("block_b", 10), "document": "block_a"}
            )
            assert block_b["data"]["valid"] is True, block_b["data"]

            fused = await call(
                session, "model_create", {"spec": boolean_spec("fused", "fuse"), "document": "block_a"}
            )
            assert fused["data"]["object"]["type"] == "Part::MultiFuse", fused["data"]["object"]
            assert abs(fused["data"]["shape"]["volume"] - 8000.0) < 1e-6, fused["data"]["shape"]

            common = await call(
                session,
                "model_create",
                {"spec": boolean_spec("common_result", "common"), "document": "block_a"},
            )
            assert common["data"]["object"]["type"] == "Part::MultiCommon", common["data"]["object"]
            assert abs(common["data"]["shape"]["volume"] - 1000.0) < 1e-6, common["data"]["shape"]

            cut = await call(
                session,
                "model_create",
                {"spec": boolean_spec("cut_result", "cut"), "document": "block_a"},
            )
            assert cut["data"]["object"]["type"] == "Part::Cut", cut["data"]["object"]
            assert abs(cut["data"]["shape"]["volume"] - 7000.0) < 1e-6, cut["data"]["shape"]

            revolved = await call(
                session, "model_create", {"spec": REVOLVED, "document": "block_a"}
            )
            assert revolved["data"]["object"]["name"] == "bushing", revolved["data"]["object"]
            expected = math.pi * (12 ** 2 - 8 ** 2) * 20
            assert abs(revolved["data"]["shape"]["volume"] - expected) < 1.0, revolved["data"]["shape"]
            assert revolved["data"]["shape"]["solids"] == 1, revolved["data"]["shape"]

            inspected = await call(session, "model_inspect", {"object": "bushing", "document": "block_a"})
            spec = inspected["data"]["model"]["feature_spec"]
            assert spec["type"] == "revolved", spec
            assert spec["operations"][0]["axis"] == "V_Axis", spec

            listed = await call(session, "model_list", {"document": "block_a"})
            object_names = {item["name"] for item in listed["data"]["objects"]}
            assert {"fused", "common_result", "cut_result", "bushing"} <= object_names, object_names

            missing = await expect_error(
                session,
                "model_create",
                {
                    "spec": boolean_spec("ghost_bool", "fuse") | {
                        "operations": [{"op": "fuse", "objects": ["block_a", "missing"]}]
                    },
                    "document": "block_a",
                },
            )
            assert missing is not None, "unknown boolean source should fail"
            assert getattr(missing, "code", None) == -32001 or "not found" in str(missing).lower(), missing

            crossing = await expect_error(
                session,
                "model_create",
                {
                    "spec": {
                        **REVOLVED,
                        "name": "crossing",
                        "sketches": [
                            {
                                "name": "profile",
                                "plane": "XY",
                                "geometry": [
                                    {"kind": "rectangle", "center": [0, 0], "width": 4, "height": 20}
                                ],
                            }
                        ],
                    },
                    "document": "block_a",
                },
            )
            assert crossing is not None and crossing.data["code"] == "REVOLVE_PROFILE_CROSSES_AXIS", crossing

            print("PHASE_7_ACCEPTANCE_OK")


def main() -> int:
    if not FREECAD_CMD.exists():
        print(f"SKIP: freecadcmd not found at {FREECAD_CMD}")
        return 0
    work = Path(tempfile.mkdtemp(prefix="freecad_mcp_phase7_"))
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

