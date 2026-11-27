"""MCP server entry point (Phase 1: bridge + read-only tools)."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from . import __version__
from .bridge.client import FreeCADBridge
from .resources import register as register_resources
from .tools import MODULES

INSTRUCTIONS = """You are connected to FreeCAD through a thin MCP operation layer.

This is Phase 1: bridge and read-only inspection only. Modeling, assembly and drawing
tools are intentionally not exposed yet; their schemas are available as resources
(schema://feature, schema://assembly, schema://drawing).

Workflow:
1. Call bridge_ping to verify the bridge and see the FreeCAD version.
2. Call bridge_status for the active document and backend.
3. Call document_list before inspecting.
4. Call document_inspect for a compact object tree, validity and topology counts.
5. Read docs://bridge-contract when you need the wire protocol or error codes.

Rules:
- Never guess document or object names; use document_list/document_inspect first.
- Raw Face/Edge indices are not part of the public contract. Semantic selectors arrive
  with the Phase 2 FeatureSpec compiler.
- Do not use any GUI automation; all operations go through the bridge.
- If the bridge is not running, start it in headless mode (preferred) or the GUI workbench.
"""


def create_server(bridge: FreeCADBridge | None = None) -> MCPServer:
    mcp = MCPServer(
        "FreeCAD AI 操作层",
        title="FreeCAD AI Operation Layer",
        description="A declarative MCP operation layer for FreeCAD (Phase 1: read-only bridge)",
        version=__version__,
        instructions=INSTRUCTIONS,
    )
    service = bridge or FreeCADBridge()
    for module in MODULES:
        module.register(mcp, service)
    register_resources(mcp)
    return mcp


def main() -> None:
    create_server().run(transport="stdio")


if __name__ == "__main__":
    main()
