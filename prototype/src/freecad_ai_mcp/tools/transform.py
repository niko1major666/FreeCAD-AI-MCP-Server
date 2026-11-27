"""Placement and transform tools."""
from __future__ import annotations

from .common import call


def register(mcp, bridge) -> None:
    @mcp.tool()
    def freecad_transform_move(
        object: str,
        vector: list[float],
        relative: bool = True,
        dry_run: bool = False,
        document: str | None = None,
    ) -> dict:
        """Move an object by [dx, dy, dz]. relative=true adds to the current position; false sets it."""
        return call(
            bridge,
            "transform.move",
            object=object,
            vector=vector,
            relative=relative,
            dry_run=dry_run,
            document=document,
        )

    @mcp.tool()
    def freecad_transform_rotate(
        object: str,
        axis: list[float],
        angle_deg: float,
        center: list[float] | None = None,
        relative: bool = True,
        dry_run: bool = False,
        document: str | None = None,
    ) -> dict:
        """Rotate an object around an axis by angle_deg. center rotates around a world-space point."""
        return call(
            bridge,
            "transform.rotate",
            object=object,
            axis=axis,
            angle_deg=angle_deg,
            center=center,
            relative=relative,
            dry_run=dry_run,
            document=document,
        )

    @mcp.tool()
    def freecad_transform_set_placement(
        object: str,
        position: list[float],
        rotation_axis: list[float] | None = None,
        rotation_angle_deg: float = 0.0,
        dry_run: bool = False,
        document: str | None = None,
    ) -> dict:
        """Set an object's absolute placement (position plus optional axis/angle rotation)."""
        spec: dict = {"position": position}
        if rotation_axis is not None:
            spec["rotation"] = {"axis": rotation_axis, "angle_deg": rotation_angle_deg}
        return call(
            bridge,
            "transform.set_placement",
            object=object,
            placement=spec,
            dry_run=dry_run,
            document=document,
        )

    @mcp.tool()
    def freecad_transform_info(object: str, document: str | None = None) -> dict:
        """Return an object's current placement."""
        return call(bridge, "transform.info", object=object, document=document)
