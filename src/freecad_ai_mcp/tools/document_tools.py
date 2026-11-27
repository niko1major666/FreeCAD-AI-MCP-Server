"""Read-only document tools for Phase 1."""
from __future__ import annotations

from .common import call


def register(mcp, bridge) -> None:
    @mcp.tool()
    def document_list() -> dict:
        """List open FreeCAD documents and identify the active one.

        Input: none.
        Preconditions: the bridge is reachable.
        Returns: the standard MCP envelope with data {documents, active}.
        Typical failures: CONNECTION_FAILED, TIMEOUT.
        No document is not an error: the documents array is empty.
        """
        return call(bridge, "documents.list", next_actions=["document_inspect"])

    @mcp.tool()
    def document_inspect(document: str | None = None, include_shape: bool = True) -> dict:
        """Inspect one document's object tree and return a compact structured summary.

        Input:
          - document: optional document Name (not Label); defaults to the active document.
          - include_shape: include B-Rep validity and topology counts (default true).
        Preconditions: the document exists.
        Returns: the standard MCP envelope with data {document, objects, tree}; warnings are
        in the envelope. Each object has name, label, type, visibility, parent, shape
        validity/topology counts, and a compact parameters map.
        Typical failures: NO_DOCUMENT (no active document), NOT_FOUND (named document missing).
        This tool never returns raw Face/Edge indices as selectors.
        """
        return call(
            bridge,
            "documents.inspect",
            document=document,
            include_shape=include_shape,
            next_actions=["document_list"],
        )
