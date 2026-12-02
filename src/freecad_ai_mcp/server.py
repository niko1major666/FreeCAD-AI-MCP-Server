"""MCP server entry point (Phase 1: bridge + read-only tools)."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from . import __version__
from .bridge.client import FreeCADBridge
from .prompts import register as register_prompts
from .resources import register as register_resources
from .tools import MODULES

INSTRUCTIONS = """You are connected to FreeCAD through a thin MCP operation layer.

This is Phase 11: bridge, read-only inspection, prismatic/revolved/lofted/boolean
modeling (create/modify/reuse), placement + native assembly, declarative TechDraw
drawings with explicit dimensions/multi-page, MCP Prompts, guidance resources and
a reproducible wheel/sdist release.

Workflow:
1. Call bridge_ping to verify the bridge and see the FreeCAD version.
2. Call bridge_status for the active document and backend.
3. Call document_list before inspecting.
4. Call document_inspect for a compact object tree, validity and topology counts.
5. Call model_create to build a prismatic/revolved/lofted part or a boolean result; use
   model_modify for incremental parameter/sketch/operation patches and
   model_create(reuse=true) to rebuild a Body while preserving its Name/Placement.
   Then model_inspect/model_list.
6. Call assembly_create with an AssemblySpec to place existing parts; follow with
   assembly_inspect/assembly_solve/assembly_add_joint as needed.
7. Call drawing_create with a DrawingSpec, then drawing_export and drawing_inspect.
   PDF/SVG export requires the GUI backend; headless returns GUI_REQUIRED.
8. For a DXF drawing, call drawing_analyze first; then drawing_import with dry_run=true
   and only after confirmation repeat it with dry_run=false. Phase 12 supports one
   single-view outer profile plus holes, not multi-view reconstruction.
9. Read docs://bridge-contract when you need the wire protocol or error codes.
10. Use MCP Prompts (model_plate, modify_part, assembly_bracket, drawing_part,
    drawing_to_3d, natural_language_demo) and resources examples://readme /
    docs://error-codes / docs://drawing-import for guided workflows.

Rules:
- Never guess document or object names; use document_list/document_inspect first.
- Raw Face/Edge indices are not part of the public contract. Use semantic ports
  such as topmost_planar_face, bottommost_planar_face, hole_axis and mount_face:<name>.
- Phase 3 defaults to placement; backend='native' supports fixed/plane_coincident with
  offset=0, one grounded part and resolved face subelements. Native failures do not
  silently fall back to placement.
- Drawing dimensions are best-effort and report partial coverage; never claim
  complete dimensioning.
- Do not use any GUI automation; all operations go through the bridge.
- If the bridge is not running, start it in headless mode (preferred) or the GUI workbench.
"""


def create_server(bridge: FreeCADBridge | None = None) -> MCPServer:
    mcp = MCPServer(
        "FreeCAD AI 操作层",
        title="FreeCAD AI Operation Layer",
        description="A declarative MCP operation layer for FreeCAD (Phase 11: v0.2.0 modeling + native assembly + drawings + prompts + release)",
        version=__version__,
        instructions=INSTRUCTIONS,
    )
    service = bridge or FreeCADBridge()
    for module in MODULES:
        module.register(mcp, service)
    register_resources(mcp)
    register_prompts(mcp)
    return mcp


def main() -> None:
    create_server().run(transport="stdio")


if __name__ == "__main__":
    main()
