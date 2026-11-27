"""Bridge/system read-only tools."""
from __future__ import annotations

from .common import call


def register(mcp, bridge) -> None:
    @mcp.tool()
    def bridge_ping() -> dict:
        """Ping the FreeCAD bridge.

        Input: none.
        Preconditions: the bridge process is running and the state file contains a valid token.
        Returns: the standard MCP envelope with data {backend, freecad_version, gui,
        assembly_available, protocol}.
        Typical failures: CONNECTION_FAILED (bridge not started), AUTH_FAILED (stale token),
        TIMEOUT (FreeCAD busy or a modal dialog is open).
        """
        return call(bridge, "bridge.ping", next_actions=["bridge_status", "document_list"])

    @mcp.tool()
    def bridge_status() -> dict:
        """Return a compact status of the connected FreeCAD bridge.

        Input: none.
        Preconditions: the MCP server has been configured with a bridge state file or env vars.
        Returns: the standard MCP envelope with data {backend, pid, documents, active_document,
        queue_depth, freecad_version, gui, assembly_available}.
        Typical failures: CONNECTION_FAILED, AUTH_FAILED.
        """
        return call(bridge, "bridge.status", next_actions=["document_list"])
