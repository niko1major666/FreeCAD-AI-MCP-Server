"""Phase 12 acceptance: DXF drawing -> parametric 3D over real MCP stdio.

Creates a 100x60 mm plate with two diameter 10 mm holes in a temporary DXF,
analyzes it, dry-runs the import, imports it through the GUI-free headless
bridge, verifies the B-Rep, and exercises ``model_modify`` on the imported Body.

    .\\.venv\\Scripts\\python.exe scripts\\acceptance_phase12.py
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
EXPECTED_VOLUME = 100 * 60 * 10 - 2 * math.pi * 5 ** 2 * 10


def _make_dxf(path: Path) -> None:
    import ezdxf

    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (100, 0), (100, 60), (0, 60)], close=True, dxfattribs={"layer": "OUTLINE"})
    msp.add_circle((30, 30), 5, dxfattribs={"layer": "HOLES"})
    msp.add_circle((70, 30), 5, dxfattribs={"layer": "HOLES"})
    doc.saveas(path)


def _make_slot_dxf(path: Path) -> None:
    import ezdxf

    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (100, 0), (100, 60), (0, 60)], close=True)
    msp.add_line((30, 30), (50, 30))
    msp.add_arc((50, 35), 5, 270, 90)
    msp.add_line((50, 40), (30, 40))
    msp.add_arc((30, 35), 5, 90, 270)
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

    work = Path(tempfile.mkdtemp(prefix="freecad_mcp_phase12_"))
    state_dir = work / "state"
    state_dir.mkdir()
    dxf_path = work / "plate.dxf"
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
        asyncio.run(_verify(server_env, dxf_path, work))
        print("PHASE_12_ACCEPTANCE_OK")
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
    print(name, "->", json.dumps(payload, ensure_ascii=False)[:700])
    if getattr(result, "isError", False) or getattr(result, "is_error", False):
        raise RuntimeError(f"{name} failed: {payload}")
    return payload


async def _expect_error(session, name: str, arguments: dict):
    from mcp.shared.exceptions import MCPError

    try:
        result = await session.call_tool(name, arguments)
    except MCPError as exc:
        print(name, "negative-path ->", str(exc)[:200])
        return
    if not (getattr(result, "isError", False) or getattr(result, "is_error", False)):
        raise RuntimeError(f"{name} should have failed but returned success")
    print(name, "negative-path ->", result.content[0].text[:300])


async def _verify(server_env: dict, dxf_path: Path, work: Path) -> None:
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

            analysis = await _call(session, "drawing_analyze", {"path": str(dxf_path)})
            data = analysis["data"]
            assert data["units"] == "mm", data
            assert data["hole_count"] == 2, data
            assert data["bbox"]["size"] == [100.0, 60.0], data
            assert "<svg" in data["preview_svg"], data

            dry = await _call(
                session,
                "drawing_import",
                {"path": str(dxf_path), "height": 10, "dry_run": True},
            )
            assert dry["data"]["feature_spec"]["parameters"]["height"] == 10.0, dry
            assert dry["data"]["payload"]["operations"][1]["through_all"] is True, dry

            created = await _call(session, "drawing_import", {"path": str(dxf_path), "height": 10})
            body = created["data"]["object"]["name"]
            assert created["data"]["valid"] is True, created
            inspected = await _call(session, "model_inspect", {"object": body})
            shape = inspected["data"]["model"]["shape"]
            assert shape["valid"] is True, shape
            assert shape["solids"] == 1, shape
            assert shape["faces"] >= 7, shape
            assert abs(shape["volume"] - EXPECTED_VOLUME) < 20, shape
            bbox = shape["bbox"]
            assert abs((bbox["z"][1] - bbox["z"][0]) - 10) < 1e-3, bbox

            modified = await _call(
                session,
                "model_modify",
                {"object": body, "patch": {"parameters": {"height": 20}}},
            )
            assert modified["data"]["valid"] is True, modified
            modified_shape = modified["data"]["shape"]
            assert abs((modified_shape["bbox"]["z"][1] - modified_shape["bbox"]["z"][0]) - 20) < 1e-3

            slot_path = work / "slot.dxf"
            _make_slot_dxf(slot_path)
            slot = await _call(
                session,
                "drawing_import",
                {"path": str(slot_path), "height": 10, "name": "slot_profile"},
            )
            slot_body = slot["data"]["object"]["name"]
            slot_shape = slot["data"]["shape"]
            assert slot_shape["valid"] is True, slot_shape
            assert abs(slot_shape["volume"] - 57214.601837) < 20, slot_shape
            slot_inspect = await _call(session, "model_inspect", {"object": slot_body})
            assert slot_inspect["data"]["model"]["shape"]["solids"] == 1

            open_path = work / "open.dxf"
            import ezdxf

            doc = ezdxf.new("R2010")
            doc.modelspace().add_line((0, 0), (100, 0))
            doc.saveas(open_path)
            await _expect_error(session, "drawing_analyze", {"path": str(open_path)})




if __name__ == "__main__":
    sys.exit(main())
