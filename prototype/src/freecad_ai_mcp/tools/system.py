"""System and connection tools."""
from __future__ import annotations

from .common import call


def register(mcp, bridge) -> None:
    @mcp.tool()
    def freecad_status() -> dict:
        """Return bridge connection details (host, port, state file, FreeCAD version) without calling FreeCAD."""
        return bridge.status()

    @mcp.tool()
    def freecad_ping() -> dict:
        """Ping the FreeCAD bridge and return the FreeCAD version and GUI state."""
        return call(bridge, "system.ping")

    @mcp.tool()
    def freecad_reconnect() -> dict:
        """Close the bridge connection, reload the state file written by the addon, and report status."""
        bridge.reload()
        return bridge.status()

    @mcp.tool()
    def freecad_capabilities() -> dict:
        """List every operation method implemented by the FreeCAD addon."""
        return call(bridge, "system.methods")
