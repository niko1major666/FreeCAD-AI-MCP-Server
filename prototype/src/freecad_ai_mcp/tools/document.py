"""Document lifecycle tools."""
from __future__ import annotations

from .common import call


def register(mcp, bridge) -> None:
    @mcp.tool()
    def freecad_document_list() -> dict:
        """List open documents and identify the active one."""
        return call(bridge, "document.list")

    @mcp.tool()
    def freecad_document_create(name: str | None = None, label: str | None = None) -> dict:
        """Create and activate a new document. FreeCAD sanitizes the internal name; label is display-only."""
        return call(bridge, "document.create", name=name, label=label)

    @mcp.tool()
    def freecad_document_open(path: str) -> dict:
        """Open an existing FCStd file by absolute path and make it the active document."""
        return call(bridge, "document.open", path=path)

    @mcp.tool()
    def freecad_document_save(path: str | None = None, overwrite: bool = False, document: str | None = None) -> dict:
        """Save the active document. Pass an absolute path for Save As; existing files require overwrite=true."""
        return call(bridge, "document.save", path=path, overwrite=overwrite, document=document)

    @mcp.tool()
    def freecad_document_close(confirm: bool = False, save: bool = False, document: str | None = None) -> dict:
        """Close a document. Requires confirm=true; set save=true to save it first."""
        return call(bridge, "document.close", confirm=confirm, save=save, document=document)

    @mcp.tool()
    def freecad_document_activate(name: str) -> dict:
        """Make an already-open document the active document."""
        return call(bridge, "document.activate", name=name)
