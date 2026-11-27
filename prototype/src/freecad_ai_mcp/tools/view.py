"""View and screenshot tools."""
from __future__ import annotations

from .common import call


def register(mcp, bridge) -> None:
    @mcp.tool()
    def freecad_view_fit() -> dict:
        """Zoom the active 3D view to fit all objects."""
        return call(bridge, "view.fit")

    @mcp.tool()
    def freecad_view_isometric() -> dict:
        """Switch the active 3D view to isometric."""
        return call(bridge, "view.isometric")

    @mcp.tool()
    def freecad_view_set(view: str = "isometric") -> dict:
        """Set the camera to top, bottom, front, rear, left, right, isometric or axonometric."""
        return call(bridge, "view.set_view", view=view)

    @mcp.tool()
    def freecad_view_screenshot(path: str, width: int = 1280, height: int = 720) -> dict:
        """Save a PNG screenshot of the active 3D view to an absolute path (requires the GUI)."""
        return call(bridge, "view.screenshot", path=path, width=width, height=height)
