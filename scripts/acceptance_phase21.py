"""Phase 21 acceptance: broken line-art repair -> parametric 3D over MCP stdio."""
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
EXPECTED_VOLUME = 567.6

SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="60mm" viewBox="0 0 100 60">
  <path id="outline" d="M0 0 L100 0 L100 60 L0 60 Z" fill="none" stroke="black"/>
  <path id="hole" d="M30 30 A5 5 0 1 1 30.001 30 Z" fill="none" stroke="black"/>
</svg>
"""


def _make_png(path: Path) -> None:
    from PIL import Image, ImageDraw

    pixels_per_mm = 10
    image = Image.new("L", (120, 80), 255)
    draw = ImageDraw.Draw(image)
    draw.line([(10, 10), (45, 10)], fill=0, width=2)
    draw.line([(57, 10), (110, 10)], fill=0, width=2)
    draw.line([(110, 10), (110, 70)], fill=0, width=2)
    draw.line([(110, 70), (10, 70)], fill=0, width=2)
    draw.line([(10, 70), (10, 10)], fill=0, width=2)
    draw.ellipse((40, 25, 60, 45), outline=0, width=2)
    image.save(path)
    _ = pixels_per_mm  # images are calibrated by pixels_per_mm at import time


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
    work = Path(tempfile.mkdtemp(prefix="freecad_mcp_phase21_"))
    state_dir = work / "state"
    state_dir.mkdir()
    png_path = work / "plate.png"
    _make_png(png_path)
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
        asyncio.run(_verify(server_env, png_path))
        print("PHASE_21_ACCEPTANCE_OK")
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


async def _verify(server_env: dict, png_path: Path) -> None:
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
            analysis = await _call(
                session,
                "drawing_analyze",
                {"path": str(png_path), "pixels_per_mm": 10, "mode": "line", "gap_close": 6},
            )
            assert analysis["data"]["units"] == "mm", analysis
            assert analysis["data"]["hole_count"] == 1, analysis
            assert abs(analysis["data"]["bbox"]["size"][0] - 10) < 0.3, analysis
            assert abs(analysis["data"]["bbox"]["size"][1] - 6) < 0.3, analysis

            dry = await _call(
                session,
                "drawing_import",
                {"path": str(png_path), "pixels_per_mm": 10, "mode": "line", "gap_close": 6, "height": 10, "dry_run": True},
            )
            assert dry["data"]["feature_specs"][0]["parameters"]["height"] == 10.0, dry

            created = await _call(
                session,
                "drawing_import",
                {"path": str(png_path), "pixels_per_mm": 10, "mode": "line", "gap_close": 6, "height": 10},
            )
            body = created["data"]["object"]["name"]
            inspected = await _call(session, "model_inspect", {"object": body})
            shape = inspected["data"]["model"]["shape"]
            assert shape["valid"] is True, shape
            assert shape["solids"] == 1, shape
            assert abs(shape["volume"] - EXPECTED_VOLUME) < 20, shape


if __name__ == "__main__":
    sys.exit(main())

