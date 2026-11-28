"""Phase 1 acceptance: headless bridge + MCP read-only tools.

Requires a local FreeCADCmd (default D:\\freecad\\bin\\freecadcmd.exe).
The script creates a sample document, starts the headless bridge, calls the
MCP tools, asserts the result, and stops the bridge.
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


def _run_freecad(script_text: str) -> str:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as handle:
        handle.write(script_text)
        script_path = handle.name
    try:
        result = subprocess.run(
            [str(FREECAD_CMD), script_path],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            raise RuntimeError(result.stdout + result.stderr)
        return result.stdout
    finally:
        Path(script_path).unlink(missing_ok=True)


def main() -> int:
    if not FREECAD_CMD.exists():
        print(f"SKIP: freecadcmd not found at {FREECAD_CMD}")
        return 0

    work = Path(tempfile.mkdtemp(prefix="freecad_mcp_phase1_"))
    sample = work / "Phase1Sample.FCStd"
    state_dir = work / "state"
    state_dir.mkdir()
    log_path = work / "bridge.log"

    _run_freecad(
        f"""
import FreeCAD
doc = FreeCAD.newDocument("Phase1Sample")
box = doc.addObject("Part::Box", "Box")
box.Length = 100
box.Width = 60
box.Height = 12
hole = doc.addObject("Part::Cylinder", "MountHole")
hole.Radius = 4.25
hole.Height = 12
doc.recompute()
doc.saveAs(r"{sample}")
print("SAMPLE_SAVED", r"{sample}")
"""
    )

    env = os.environ.copy()
    env["FREECAD_MCP_STATE_DIR"] = str(state_dir)
    env["FREECAD_MCP_OPEN"] = str(sample)
    log = log_path.open("w", encoding="utf-8")
    process = subprocess.Popen(
        [
            str(FREECAD_CMD),
            "bridge/headless_bridge.py",
        ],
        cwd=ROOT,
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
        text=True,
    )

    state_file = state_dir / "bridge.json"
    try:
        for _ in range(80):
            if state_file.exists():
                break
            if process.poll() is not None:
                break
            time.sleep(0.5)
        if not state_file.exists():
            log.close()
            print("Bridge did not start. Log:\n" + log_path.read_text(encoding="utf-8", errors="replace"))
            return 1

        server_env = env.copy()
        server_env["FREECAD_MCP_STATE_FILE"] = str(state_file)
        for name in ("FREECAD_MCP_BACKEND", "FREECAD_MCP_HOST", "FREECAD_MCP_PORT", "FREECAD_MCP_TOKEN"):
            server_env.pop(name, None)

        async def call(session, name: str, arguments: dict | None = None):
            result = await session.call_tool(name, arguments or {})
            payload = json.loads(result.content[0].text)
            print(name, "->", json.dumps(payload, ensure_ascii=False)[:500])
            if getattr(result, "isError", False) or getattr(result, "is_error", False):
                raise RuntimeError(f"{name} failed: {payload}")
            return payload

        async def verify() -> None:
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

                    tools = await session.list_tools()
                    names = {tool.name for tool in tools.tools}
                    required = {"bridge_ping", "bridge_status", "document_list", "document_inspect"}
                    assert required <= names, names

                    resources = await session.list_resources()
                    uris = {str(resource.uri) for resource in resources.resources}
                    assert {
                        "docs://architecture-prompt",
                        "docs://bridge-contract",
                        "schema://feature",
                        "schema://assembly",
                        "schema://drawing",
                    } <= uris, uris
                    feature_schema = await session.read_resource("schema://feature")
                    feature_text = getattr(feature_schema.contents[0], "text", "") or getattr(
                        feature_schema.contents[0], "content", ""
                    )
                    assert "FeatureSpec" in feature_text

                    ping = await call(session, "bridge_ping")
                    assert ping["data"]["backend"] == "headless", ping
                    assert ping["data"]["freecad_version"].startswith("1.0"), ping
                    status = await call(session, "bridge_status")
                    assert status["data"]["documents"] >= 1, status
                    documents = await call(session, "document_list")
                    assert "Phase1Sample" in {doc["name"] for doc in documents["data"]["documents"]}, documents
                    inspected = await call(session, "document_inspect")
                    objects = {obj["name"]: obj for obj in inspected["data"]["objects"]}
                    assert "Box" in objects and "MountHole" in objects, objects.keys()
                    assert objects["Box"]["shape"]["valid"] is True, objects["Box"]
                    assert objects["Box"]["shape"]["solids"] == 1, objects["Box"]
                    print("PHASE1_ACCEPTANCE_OK")

        asyncio.run(verify())
        return 0
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
        log.close()
        print(f"WORK_DIR {work}")


if __name__ == "__main__":
    sys.exit(main())
