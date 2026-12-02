"""Phase 13 acceptance: multiple DXF profiles -> multiple parametric Bodies.

Creates a 100x60 plate with Ø10 hole and a 40x20 tab with Ø6 hole in one DXF,
imports both profiles in one `drawing_import(profiles="all")` call, and verifies
two valid bodies plus the `profiles="first"` compatibility path.

    .\\.venv\\Scripts\\python.exe scripts\\acceptance_phase13.py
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
EXPECTED = {
    "plate_part": 100 * 60 * 10 - math.pi * 5 ** 2 * 10,
    "tab_part": 40 * 20 * 10 - math.pi * 3 ** 2 * 10,
}
EXPECTED_TAB_5 = 40 * 20 * 5 - math.pi * 3 ** 2 * 5


def _make_dxf(path: Path) -> None:
    import ezdxf

    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (100, 0), (100, 60), (0, 60)], close=True)
    msp.add_circle((30, 30), 5)
    msp.add_lwpolyline([(120, 0), (160, 0), (160, 20), (120, 20)], close=True)
    msp.add_circle((140, 10), 3)
    doc.saveas(path)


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

    work = Path(tempfile.mkdtemp(prefix="freecad_mcp_phase13_"))
    state_dir = work / "state"
    state_dir.mkdir()
    dxf_path = work / "two_parts.dxf"
    _make_dxf(dxf_path)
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
            print("Bridge did not start. Log tail:\n" + log_path.read_text(encoding="utf-8", errors="replace")[-4000:])
            return 1

        server_env = env.copy()
        server_env["FREECAD_MCP_STATE_FILE"] = str(state_file)
        for name in ("FREECAD_MCP_BACKEND", "FREECAD_MCP_HOST", "FREECAD_MCP_PORT", "FREECAD_MCP_TOKEN"):
            server_env.pop(name, None)
        asyncio.run(_verify(server_env, dxf_path))
        print("PHASE_13_ACCEPTANCE_OK")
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
    print(name, "->", json.dumps(payload, ensure_ascii=False)[:800])
    if getattr(result, "isError", False) or getattr(result, "is_error", False):
        raise RuntimeError(f"{name} failed: {payload}")
    return payload


async def _verify(server_env: dict, dxf_path: Path) -> None:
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
            assert {"drawing_analyze", "drawing_import"} <= names, names

            analysis = await _call(session, "drawing_analyze", {"path": str(dxf_path), "include_preview": False})
            assert analysis["data"]["profile_count"] == 2, analysis
            assert len(analysis["data"]["profiles"]) == 2, analysis

            dry = await _call(
                session,
                "drawing_import",
                {"path": str(dxf_path), "height": 10, "dry_run": True},
            )
            assert len(dry["data"]["feature_specs"]) == 2, dry
            assert [item["name"] for item in dry["data"]["feature_specs"]] == [
                "two_parts_01",
                "two_parts_02",
            ], dry

            created = await _call(session, "drawing_import", {"path": str(dxf_path), "height": 10})
            bodies = [item["object"]["name"] for item in created["data"]["objects"]]
            assert len(bodies) == 2, created
            for body, expected_volume in zip(bodies, EXPECTED.values()):
                inspected = await _call(session, "model_inspect", {"object": body})
                shape = inspected["data"]["model"]["shape"]
                assert shape["valid"] is True, shape
                assert shape["solids"] == 1, shape
                assert abs(shape["volume"] - expected_volume) < 20, (body, shape, expected_volume)

            height_created = await _call(
                session,
                "drawing_import",
                {
                    "path": str(dxf_path),
                    "heights": [10, 5],
                    "name": "height_parts",
                },
            )
            height_bodies = [item["object"]["name"] for item in height_created["data"]["objects"]]
            assert len(height_bodies) == 2, height_created
            for body, expected_volume, expected_z in zip(
                height_bodies,
                [EXPECTED["plate_part"], EXPECTED_TAB_5],
                [10, 5],
            ):
                inspected = await _call(session, "model_inspect", {"object": body})
                shape = inspected["data"]["model"]["shape"]
                assert shape["valid"] is True, shape
                z_span = shape["bbox"]["z"][1] - shape["bbox"]["z"][0]
                assert abs(z_span - expected_z) < 1e-3, (body, shape)
                assert abs(shape["volume"] - expected_volume) < 20, (body, shape, expected_volume)
            print("PHASE_14_HEIGHTS_OK")


            first = await _call(
                session,
                "drawing_import",
                {
                    "path": str(dxf_path),
                    "height": 10,
                    "profiles": "first",
                    "name": "single_part",
                    "dry_run": True,
                },
            )
            assert len(first["data"]["feature_specs"]) == 1, first
            assert first["data"]["feature_specs"][0]["name"] == "single_part", first


if __name__ == "__main__":
    sys.exit(main())

