"""Phase 9 acceptance: lofted, multi-hole modify and chained boolean.

    .\\.venv\\Scripts\\python.exe scripts\\acceptance_phase9.py

Expected final line: PHASE_9_ACCEPTANCE_OK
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
SPECS = ROOT / "examples" / "specs"
FREECAD_CMD = Path(os.environ.get("FREECAD_CMD", r"D:\freecad\bin\freecadcmd.exe"))


def load(name: str) -> dict:
    return json.loads((SPECS / name).read_text(encoding="utf-8"))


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


CHAINED = {
    "name": "chained_result",
    "type": "boolean",
    "parameters": {},
    "operations": [
        {"op": "fuse", "name": "merged", "objects": ["block_a", "block_b"]},
        {"op": "cut", "name": "final", "base": "merged", "tools": ["block_c"]},
    ],
    "output": "final",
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

            loft = await call(session, "model_create", {"spec": load("loft.json")})
            loft_data = loft["data"]
            assert loft_data["valid"] is True, loft_data
            assert abs(loft_data["shape"]["volume"] - 18666.667) < 1.0, loft_data["shape"]
            assert abs(loft_data["shape"]["bbox"]["z"][1] - 20.0) < 1e-6, loft_data["shape"]
            assert loft_data["object"]["type"] == "PartDesign::Body", loft_data["object"]

            plate = await call(
                session,
                "model_create",
                {"spec": load("plate_two_holes.json"), "document": "transition"},
            )
            plate_volume = 100 * 60 * 12 - 2 * math.pi * 4.25 ** 2 * 12
            assert abs(plate["data"]["shape"]["volume"] - plate_volume) < 2.0, plate["data"]["shape"]

            modified = await call(
                session,
                "model_modify",
                {"object": "plate_two_holes", "patch": {"parameters": {"hole_diameter": 10}}},
            )
            modified_volume = 100 * 60 * 12 - 2 * math.pi * 5 ** 2 * 12
            assert abs(modified["data"]["shape"]["volume"] - modified_volume) < 2.0, modified["data"]["shape"]
            inspected = await call(
                session,
                "model_inspect",
                {"object": "plate_two_holes", "document": "transition"},
            )
            radii = [
                item["radius"]
                for item in inspected["data"]["model"]["feature_spec"]["sketches"][1]["geometry"]
            ]
            assert radii == [5.0, 5.0], radii

            for name, size in (("block_a", 20), ("block_b", 10), ("block_c", 5)):
                created = await call(
                    session,
                    "model_create",
                    {"spec": block_spec(name, size), "document": "transition"},
                )
                assert created["data"]["valid"] is True, created["data"]

            chained = await call(
                session,
                "model_create",
                {"spec": CHAINED, "document": "transition"},
            )
            data = chained["data"]
            assert data["object"]["name"] == "final", data["object"]
            assert data["object"]["type"] == "Part::Cut", data["object"]
            assert data["features"] == ["merged", "final"], data
            assert abs(data["shape"]["volume"] - 7875.0) < 1e-6, data["shape"]
            assert "objects_created" and "merged" in chained["objects_created"], chained

            mixed = load("loft.json")
            mixed["sketches"][1]["plane"] = "XZ"
            plane_error = await expect_error(
                session, "model_create", {"spec": mixed, "document": "transition"}
            )
            assert plane_error is not None and plane_error.data["code"] == "LOFT_PLANES_MISMATCH", plane_error

            forward = {
                **CHAINED,
                "name": "forward",
                "operations": [
                    {"op": "cut", "name": "final2", "base": "merged2", "tools": ["block_c"]},
                    {"op": "fuse", "name": "merged2", "objects": ["block_a", "block_b"]},
                ],
            }
            forward_error = await expect_error(
                session, "model_create", {"spec": forward, "document": "transition"}
            )
            assert forward_error is not None and forward_error.data["code"] == "BOOLEAN_FORWARD_REFERENCE", forward_error

            print("PHASE_9_ACCEPTANCE_OK")


def main() -> int:
    if not FREECAD_CMD.exists():
        print(f"SKIP: freecadcmd not found at {FREECAD_CMD}")
        return 0
    work = Path(tempfile.mkdtemp(prefix="freecad_mcp_phase9_"))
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

