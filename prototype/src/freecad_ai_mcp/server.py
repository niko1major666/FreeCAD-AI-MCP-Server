"""MCP server entry point."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from . import __version__
from .bridge import FreeCADBridge
from .tools import MODULES

INSTRUCTIONS = """You are connected to a live FreeCAD session through a transactional operation layer.

Workflow:
1. Call freecad_status and freecad_ping first to verify the bridge.
2. Inspect before modifying: freecad_scene_summary, freecad_object_info, freecad_selection.
3. For multi-step edits, wrap work in an explicit transaction:
   freecad_transaction_begin -> operations -> freecad_transaction_commit
   (or freecad_transaction_rollback on failure).
4. Every mutating tool accepts dry_run=true. A dry run executes inside a rollback
   transaction and returns the intended result without changing the document.
5. Destructive tools (freecad_object_delete, freecad_document_close) require confirm=true.
6. Use object names returned by the scene tools; never guess names.
7. Sketch workflow: freecad_body_create -> freecad_sketch_create ->
   freecad_sketch_add_geometry -> freecad_sketch_add_constraint ->
   freecad_partdesign_pad/pocket -> freecad_partdesign_fillet/chamfer.
8. Export with absolute paths. Existing files are protected unless overwrite=true.
9. The layer never executes arbitrary Python; use the semantic tools instead.
"""


def create_server(bridge: FreeCADBridge | None = None) -> MCPServer:
    mcp = MCPServer(
        "FreeCAD AI 操作层",
        title="FreeCAD AI Operation Layer",
        description="A transactional MCP operation layer for controlling a live FreeCAD session",
        version=__version__,
        instructions=INSTRUCTIONS,
    )
    service = bridge or FreeCADBridge()
    for module in MODULES:
        module.register(mcp, service)
    return mcp


def main() -> None:
    create_server().run(transport="stdio")


if __name__ == "__main__":
    main()
