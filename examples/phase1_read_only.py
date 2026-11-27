"""Example: call the Phase 1 read-only MCP tools.

Start the bridge first:
    D:\\freecad\\bin\\freecadcmd.exe bridge\\headless_bridge.py --open sample.FCStd
Then run:
    python examples\\phase1_read_only.py
"""
from __future__ import annotations

import asyncio
import json

from freecad_ai_mcp.server import create_server


async def main() -> None:
    mcp = create_server()

    async def call(name: str, arguments: dict | None = None):
        result = await mcp.call_tool(name, arguments or {})
        payload = json.loads(result.content[0].text)
        print(name, "->", json.dumps(payload, ensure_ascii=False, indent=2)[:1200])
        return payload

    await call("bridge_ping")
    await call("bridge_status")
    await call("document_list")
    await call("document_inspect")


if __name__ == "__main__":
    asyncio.run(main())
