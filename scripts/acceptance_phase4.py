"""Phase 4 acceptance: declarative TechDraw drawings over real MCP stdio.

Two passes:
1. headless bridge: page/views are created, PDF/SVG export returns GUI_REQUIRED,
   DXF works with a VIEW_GEOMETRY_UNAVAILABLE warning;
2. offscreen GUI bridge: views project real edges, dimensions are applied, and
   PDF/SVG/DXF files are produced.

    .\\.venv\\Scripts\\python.exe scripts\\acceptance_phase4.py

Expected final line: PHASE_4_ACCEPTANCE_OK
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
FREECAD_EXE = Path(os.environ.get("FREECAD_EXE", r"D:\freecad\bin\freecad.exe"))
GUI_REQUIRED = -32007

PLATE_SPEC = {
    "name": "Plate",
    "type": "prismatic",
    "parameters": {"length": 100, "width": 60, "height": 12},
    "base_plane": "XY",
    "sketches": [
        {
            "name": "plate_profile",
            "plane": "XY",
            "geometry": [{"kind": "rectangle", "center": [0, 0], "width": 100, "height": 60}],
        }
    ],
    "operations": [{"op": "pad", "sketch": "sketch:plate_profile", "length": 12}],
    "output": "Plate",
}


def drawing_spec(dimensions: str, path: Path) -> dict:
    return {
        "source": "Plate",
        "template": "A4_landscape",
        "views": [{"type": "front"}, {"type": "top"}, {"type": "right"}],
        "scale": "auto",
        "dimensions": dimensions,
        "output": {"format": "pdf", "path": str(path)},
    }
def _start_headless(state_dir: Path, log_path: Path):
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


def _start_gui(work: Path, state_dir: Path, log_path: Path):
    bootstrap = work / "gui_bridge_bootstrap.py"
    bootstrap.write_text(
        "import sys\n"
        f"sys.path.insert(0, {str(ROOT / 'bridge')!r})\n"
        "from FreeCADMCPBridge.server_manager import start_server\n"
        "start_server()\n",
        encoding="utf-8",
    )
    env = os.environ.copy()
    env["FREECAD_MCP_STATE_DIR"] = str(state_dir)
    env["QT_QPA_PLATFORM"] = "offscreen"
    env.pop("FREECAD_MCP_OPEN", None)
    log = log_path.open("w", encoding="utf-8")
    process = subprocess.Popen(
        [str(FREECAD_EXE), str(bootstrap)],
        cwd=ROOT,
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
        text=True,
    )
    return process, log, env, state_dir / "bridge.json"


def _wait_state(process, state_file: Path, log_path: Path) -> dict | None:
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


def _server_env(env: dict, state_file: Path) -> dict:
    server_env = env.copy()
    server_env["FREECAD_MCP_STATE_FILE"] = str(state_file)
    for name in ("FREECAD_MCP_BACKEND", "FREECAD_MCP_HOST", "FREECAD_MCP_PORT", "FREECAD_MCP_TOKEN"):
        server_env.pop(name, None)
    return server_env


def _stop(process, log) -> None:
    process.terminate()
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        process.kill()
    try:
        log.close()
    except Exception:
        pass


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

async def _verify_headless(server_env: dict, work: Path) -> None:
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
                "model_create",
                "model_inspect",
                "model_list",
                "assembly_create",
                "assembly_add_joint",
                "assembly_solve",
                "assembly_inspect",
                "assembly_list",
                "drawing_create",
                "drawing_export",
                "drawing_inspect",
            }
            assert expected <= names, names

            plate = await _call(session, "model_create", {"spec": PLATE_SPEC})
            assert plate["data"]["valid"] is True, plate["data"]

            pdf_path = work / "headless.pdf"
            created = await _call(
                session,
                "drawing_create",
                {"spec": drawing_spec("none", pdf_path), "document": "Plate"},
            )
            data = created["data"]
            assert data["page"]["scale"] == "1:1", data
            assert data["selected_scale"] == "1:1", data
            assert data["scale_source"] == "auto", data
            assert len(data["views"]) == 3, data["views"]
            assert data["dimensioning"] == "none", data
            assert create_page_ok(data["page"]["name"], "Plate"), data["page"]

            pdf_error = await _expect_error(
                session,
                "drawing_export",
                {"page": data["page"]["name"], "format": "pdf", "path": str(pdf_path), "document": "Plate"},
            )
            assert pdf_error is not None, "headless PDF export should raise GUI_REQUIRED"
            assert getattr(pdf_error, "code", None) == GUI_REQUIRED or "GUI" in str(pdf_error), pdf_error

            dxf_path = work / "headless.dxf"
            dxf = await _call(
                session,
                "drawing_export",
                {"page": data["page"]["name"], "format": "dxf", "path": str(dxf_path), "document": "Plate"},
            )
            assert dxf["data"]["bytes"] > 0, dxf
            assert "VIEW_GEOMETRY_UNAVAILABLE" in dxf["warnings"], dxf["warnings"]
            assert dxf_path.is_file(), dxf_path

            inspected = await _call(session, "drawing_inspect", {"page": data["page"]["name"], "document": "Plate"})
            pages = inspected["data"]["pages"]
            assert len(pages) == 1, pages
            assert len(pages[0]["views"]) == 3, pages[0]
            assert pages[0]["scale"] == "1:1", pages[0]
            print("PHASE_4_HEADLESS_OK")


def create_page_ok(name: str, prefix: str) -> bool:
    return bool(name) and name.startswith(prefix)

async def _verify_gui(server_env: dict, work: Path) -> None:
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
            plate = await _call(session, "model_create", {"spec": PLATE_SPEC})
            assert plate["data"]["valid"] is True, plate["data"]

            pdf_path = work / "plate.pdf"
            created = await _call(
                session,
                "drawing_create",
                {"spec": drawing_spec("auto", pdf_path), "document": "Plate"},
            )
            data = created["data"]
            assert data["selected_scale"] == "1:1", data
            assert data["scale_source"] == "auto", data
            assert len(data["views"]) == 3, data["views"]
            assert all(view["edges"] > 0 for view in data["views"]), data["views"]
            assert data["dimensioning"] == "partial", data
            assert data["dimensions_applied"], data
            page = data["page"]["name"]

            exported = await _call(
                session,
                "drawing_export",
                {"page": page, "format": "pdf", "path": str(pdf_path), "document": "Plate"},
            )
            assert exported["data"]["bytes"] > 10000, exported
            assert pdf_path.read_bytes()[:4] == b"%PDF", "PDF header missing"

            svg_path = work / "plate.svg"
            exported_svg = await _call(
                session,
                "drawing_export",
                {"page": page, "format": "svg", "path": str(svg_path), "document": "Plate"},
            )
            assert exported_svg["data"]["bytes"] > 5000, exported_svg
            head = svg_path.read_text(encoding="utf-8", errors="replace")[:200].lower()
            assert "<svg" in head or head.startswith("<?xml"), head

            dxf_path = work / "plate.dxf"
            exported_dxf = await _call(
                session,
                "drawing_export",
                {"page": page, "format": "dxf", "path": str(dxf_path), "document": "Plate"},
            )
            assert exported_dxf["data"]["bytes"] > 1000, exported_dxf
            assert "VIEW_GEOMETRY_UNAVAILABLE" not in exported_dxf["warnings"], exported_dxf

            inspected = await _call(session, "drawing_inspect", {"page": page, "document": "Plate"})
            page_info = inspected["data"]["pages"][0]
            assert len(page_info["views"]) == 3, page_info
            assert len(page_info["dimensions"]) >= 3, page_info
            assert page_info["last_export"]["bytes"] > 1000, page_info
            assert page_info["last_export"]["exists"] is True, page_info
            print("PHASE_4_GUI_OK")


def main() -> int:
    if not FREECAD_CMD.exists():
        print(f"SKIP: freecadcmd not found at {FREECAD_CMD}")
        return 0
    if not FREECAD_EXE.exists():
        print(f"SKIP: freecad GUI not found at {FREECAD_EXE}")
        return 0

    work = Path(tempfile.mkdtemp(prefix="freecad_mcp_phase4_"))

    headless_state = work / "headless_state"
    headless_state.mkdir()
    process, log, env, state_file = _start_headless(headless_state, work / "headless.log")
    try:
        state = _wait_state(process, state_file, work / "headless.log")
        if state is None:
            log.close()
            tail = (work / "headless.log").read_text(encoding="utf-8", errors="replace")[-4000:]
            print("Headless bridge did not start. Log tail:\n" + tail)
            return 1
        assert state.get("gui") is False, state
        asyncio.run(_verify_headless(_server_env(env, state_file), work))
    finally:
        _stop(process, log)

    gui_state = work / "gui_state"
    gui_state.mkdir()
    process, log, env, state_file = _start_gui(work, gui_state, work / "gui.log")
    try:
        state = _wait_state(process, state_file, work / "gui.log")
        if state is None:
            log.close()
            tail = (work / "gui.log").read_text(encoding="utf-8", errors="replace")[-4000:]
            print("GUI bridge did not start. Log tail:\n" + tail)
            return 1
        assert state.get("gui") is True and state.get("backend") == "gui", state
        asyncio.run(_verify_gui(_server_env(env, state_file), work))
    finally:
        _stop(process, log)

    print("PHASE_4_ACCEPTANCE_OK")
    print(f"WORK_DIR {work}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

