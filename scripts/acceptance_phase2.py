"""Phase 2 acceptance: FeatureSpec compiler + model tools over real MCP stdio.

Creates a 100x60x12 plate with a centered diameter 8.5 through hole through
``model_create`` and verifies the B-Rep with ``model_inspect``.

    .\\.venv\\Scripts\\python.exe scripts\\acceptance_phase2.py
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
            "constraints": [{"kind": "diameter", "geometry": 0, "value": 8.5}],
        },
    ],
    "operations": [
        {"op": "pad", "sketch": "sketch:base_profile", "length": 12},
        {"op": "pocket", "sketch": "sketch:center_hole", "depth": 12, "through_all": True},
    ],
    "output": "mounting_plate",
}

EXPECTED_VOLUME = 100 * 60 * 12 - math.pi * 4.25 ** 2 * 12  # ~71318.7 mm^3


def _start_bridge(work: Path, state_dir: Path, log_path: Path):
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

    work = Path(tempfile.mkdtemp(prefix="freecad_mcp_phase2_"))
    state_dir = work / "state"
    state_dir.mkdir()
    log_path = work / "bridge.log"
    process, log, env = _start_bridge(work, state_dir, log_path)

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
    except MCPError as exc:  # structured compiler/bridge error surfaces as MCPError
        print(name, "negative-path ->", str(exc)[:200])
        return
    if not (getattr(result, "isError", False) or getattr(result, "is_error", False)):
        raise RuntimeError(f"{name} should have failed but returned success")
    print(name, "negative-path ->", result.content[0].text[:300])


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
            }
            # Phase 3 adds assembly_* tools; Phase 1/2 tools must stay available.
            assert expected <= names, names

            created = await _call(session, "model_create", {"spec": SPEC})
            assert created["ok"] is True, created
            assert created["objects_created"], created
            assert created["data"]["valid"] is True, created["data"]
            body = created["data"]["object"]["name"]

            inspected = await _call(session, "model_inspect", {"object": body})
            model = inspected["data"]["model"]
            shape = model["shape"]
            assert shape["valid"] is True, shape
            assert shape["solids"] == 1, shape
            assert shape["faces"] >= 7, shape  # 4 sides + top + bottom + hole cylinder
            assert shape["edges"] >= 12, shape
            assert abs(shape["volume"] - EXPECTED_VOLUME) < 20, shape["volume"]
            bbox = shape["bbox"]
            assert abs((bbox["x"][1] - bbox["x"][0]) - 100) < 1e-3, bbox
            assert abs((bbox["y"][1] - bbox["y"][0]) - 60) < 1e-3, bbox
            assert abs((bbox["z"][1] - bbox["z"][0]) - 12) < 1e-3, bbox
            assert "all_vertical_edges" in model["selectors"], model["selectors"]
            assert any(sel.startswith("hole:") for sel in model["selectors"]), model["selectors"]

            listed = await _call(session, "model_list", {})
            roles = {obj["role"] for obj in listed["data"]["objects"]}
            assert "body" in roles, roles
            assert body in {obj["name"] for obj in listed["data"]["objects"]}, listed

            broken = dict(SPEC)
            broken["operations"] = [{"op": "pad", "sketch": "sketch:ghost", "length": 12}]
            await _expect_error(session, "model_create", {"spec": broken})
            print("PHASE_2_ACCEPTANCE_OK")


if __name__ == "__main__":
    sys.exit(main())
