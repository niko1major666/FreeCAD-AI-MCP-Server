"""Scene inspection tools."""
from __future__ import annotations

from .common import call


def register(mcp, bridge) -> None:
    @mcp.tool()
    def freecad_scene_summary(include_shape: bool = False, document: str | None = None) -> dict:
        """Inspect the active document: object names, labels, types, visibility, selection and optional shape statistics."""
        return call(bridge, "scene.summary", include_shape=include_shape, document=document)

    @mcp.tool()
    def freecad_object_info(
        name: str,
        include_shape: bool = True,
        include_properties: bool = True,
        document: str | None = None,
    ) -> dict:
        """Return one object's type, shape statistics and properties."""
        return call(
            bridge,
            "scene.object",
            name=name,
            include_shape=include_shape,
            include_properties=include_properties,
            document=document,
        )

    @mcp.tool()
    def freecad_selection() -> dict:
        """Return the current FreeCAD GUI selection (objects and sub-elements)."""
        return call(bridge, "scene.selection")
