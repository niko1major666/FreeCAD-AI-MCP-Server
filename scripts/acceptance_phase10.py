"""Phase 10 acceptance: explicit dimensions and multi-page drawings (GUI/offscreen).

    .\\.venv\\Scripts\\python.exe scripts\\acceptance_phase10.py

Expected final line: PHASE_10_ACCEPTANCE_OK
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
FREECAD_EXE = Path(os.environ.get("FREECAD_EXE", r"D:\freecad\bin\freecad.exe"))

PLATE = {
    "name": "plate_two_holes",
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
            "name": "two_holes",
            "plane": "XY",
            "geometry": [
                {"kind": "circle", "center": [-25, 0], "radius": 4.25},
                {"kind": "circle", "center": [25, 0], "radius": 4.25},
            ],
            "constraints": [
                {"kind": "diameter", "geometry": 0, "value": 8.5},
                {"kind": "diameter", "geometry": 1, "value": 8.5},
            ],
        },
    ],
    "operations": [
        {"op": "pad", "sketch": "sketch:base_profile", "length": 12},
        {"op": "pocket", "sketch": "sketch:two_holes", "depth": 12, "through_all": True},
    ],
    "output": "plate_two_holes",
}


def drawing_spec(pdf_path: Path) -> dict:
    return {
        "source": "plate_two_holes",
        "template": "A4_landscape",
        "views": [{"type": "front"}, {"type": "top"}, {"type": "right"}],
        "scale": "auto",
        "dimensions": "explicit",
        "dimension_requests": [
            {"view": "front", "kind": "length"},
            {"view": "front", "kind": "width"},
            {"view": "top", "kind": "diameter"},
        ],
        "output": {"format": "pdf", "path": str(pdf_path)},
    }


def second_page_spec(dxf_path: Path) -> dict:
    return {
        "source": "plate_two_holes",
        "template": "A4_portrait",
        "views": [{"type": "top"}],
        "scale": "auto",
        "dimensions": "none",
        "output": {"format": "dxf", "path": str(dxf_path)},
    }


def start_gui(work: Path, state_dir: Path, log_path: Path):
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
async def verify(server_env: dict, work: Path) -> None:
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
            plate = await call(session, "model_create", {"spec": PLATE})
            assert plate["data"]["valid"] is True, plate["data"]

            pdf_path = work / "plate.pdf"
            created = await call(
                session,
                "drawing_create",
                {"spec": drawing_spec(pdf_path), "document": "plate_two_holes"},
            )
            data = created["data"]
            assert data["dimensioning"] == "partial", data
            applied = data["dimensions_applied"]
            assert "front_length" in applied, applied
            assert "front_width" in applied, applied
            assert any(label.startswith("top_diameter_") for label in applied), applied
            texts = " ".join(item.get("text", "") for item in data["dimensions_detail"])
            assert "100.0" in texts and "12.0" in texts and "8.5" in texts, texts
            page = data["page"]["name"]

            exported = await call(
                session,
                "drawing_export",
                {"page": page, "format": "pdf", "path": str(pdf_path), "document": "plate_two_holes"},
            )
            assert exported["data"]["bytes"] > 10000, exported
            assert pdf_path.read_bytes()[:4] == b"%PDF", "PDF header missing"

            inspected = await call(
                session, "drawing_inspect", {"page": page, "document": "plate_two_holes"}
            )
            page_info = inspected["data"]["pages"][0]
            assert len(page_info["dimensions"]) >= 4, page_info
            assert page_info["dimensioning"] == "partial", page_info

            dxf_path = work / "portrait.dxf"
            second = await call(
                session,
                "drawing_create",
                {"spec": second_page_spec(dxf_path), "document": "plate_two_holes"},
            )
            second_page = second["data"]["page"]["name"]
            assert second_page != page, (page, second_page)
            assert second["data"]["dimensioning"] == "none", second["data"]

            dxf = await call(
                session,
                "drawing_export",
                {"page": second_page, "format": "dxf", "path": str(dxf_path), "document": "plate_two_holes"},
            )
            assert dxf["data"]["bytes"] > 0, dxf
            assert "VIEW_GEOMETRY_UNAVAILABLE" not in dxf["warnings"], dxf

            all_pages = await call(session, "drawing_inspect", {"document": "plate_two_holes"})
            names = {item["name"] for item in all_pages["data"]["pages"]}
            assert {page, second_page} <= names, names
            assert len(names) >= 2, names

            broken = drawing_spec(work / "broken.pdf")
            broken["dimension_requests"] = [{"view": "side", "kind": "length"}]
            error = await expect_error(
                session, "drawing_create", {"spec": broken, "document": "plate_two_holes"}
            )
            assert error is not None and error.data["code"] == "DRAWING_DIMENSION_VIEW_UNKNOWN", error

            print("PHASE_10_ACCEPTANCE_OK")


def main() -> int:
    if not FREECAD_EXE.exists():
        print(f"SKIP: FreeCAD GUI not found at {FREECAD_EXE}")
        return 0
    work = Path(tempfile.mkdtemp(prefix="freecad_mcp_phase10_"))
    state_dir = work / "state"
    state_dir.mkdir()
    process, log, env, state_file = start_gui(work, state_dir, work / "gui.log")
    try:
        state = wait_state(process, state_file)
        if state is None:
            log.close()
            tail = (work / "gui.log").read_text(encoding="utf-8", errors="replace")[-4000:]
            print("GUI bridge did not start. Log tail:\n" + tail)
            return 1
        assert state.get("gui") is True, state
        asyncio.run(verify(server_env(env, state_file), work))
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

