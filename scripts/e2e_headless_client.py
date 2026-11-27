"""End-to-end test: MCP tools -> bridge client -> TCP -> headless FreeCADCmd."""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from freecad_ai_mcp.bridge import FreeCADBridge  # noqa: E402
from freecad_ai_mcp.server import create_server  # noqa: E402


async def call(mcp, name: str, arguments: dict | None = None):
    result = await mcp.call_tool(name, arguments or {})
    texts = [item.text for item in result.content if getattr(item, "type", "") == "text"]
    payload = json.loads(texts[0]) if texts else None
    print(name, "->", json.dumps(payload, ensure_ascii=False)[:300])
    if result.is_error:
        raise RuntimeError(f"{name} failed: {payload}")
    return payload


async def main() -> None:
    bridge = FreeCADBridge()
    print("STATUS", bridge.status())
    mcp = create_server(bridge)

    await call(mcp, "freecad_ping")
    await call(mcp, "freecad_document_create", {"name": "E2E"})
    await call(mcp, "freecad_primitive_create", {"kind": "box", "length": 10, "width": 8, "height": 6})
    scene = await call(mcp, "freecad_scene_summary", {"include_shape": True})
    assert any(obj["name"] == "Box" for obj in scene["objects"])

    export_path = os.path.join(tempfile.gettempdir(), "freecad_ai_mcp_e2e.step")
    await call(mcp, "freecad_export", {"path": export_path, "overwrite": True})
    assert os.path.exists(export_path) and os.path.getsize(export_path) > 0

    await call(mcp, "freecad_transaction_begin", {"label": "e2e"})
    await call(mcp, "freecad_primitive_create", {"kind": "cylinder", "radius": 2, "height": 5})
    await call(mcp, "freecad_transaction_rollback")

    final = await call(mcp, "freecad_scene_summary")
    names = [obj["name"] for obj in final["objects"]]
    print("OBJECTS", names)
    assert "Box" in names
    assert not any(name.startswith("Cylinder") for name in names)
    print("E2E_OK")


asyncio.run(main())
