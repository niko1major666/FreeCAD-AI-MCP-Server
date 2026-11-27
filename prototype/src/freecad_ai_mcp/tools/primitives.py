"""Part primitive tools."""
from __future__ import annotations

from .common import call, placement_spec


def register(mcp, bridge) -> None:
    @mcp.tool()
    def freecad_primitive_create(
        kind: str,
        length: float = 10.0,
        width: float = 10.0,
        height: float = 10.0,
        radius: float = 5.0,
        radius2: float = 2.0,
        angle: float = 360.0,
        name: str | None = None,
        label: str | None = None,
        position: list[float] | None = None,
        rotation_axis: list[float] | None = None,
        rotation_angle_deg: float = 0.0,
        dry_run: bool = False,
        document: str | None = None,
    ) -> dict:
        """Create a Part primitive in the active document.

        kind: box, cylinder, sphere, cone, torus or wedge.
        Dimensions: length/width/height (box, wedge), radius/height (cylinder),
        radius (sphere), radius/radius2/height (cone), radius/radius2 (torus).
        angle is the sweep angle in degrees (360 = full).
        dry_run=true previews the result in a rollback transaction.
        """
        placement = placement_spec(position, rotation_axis, rotation_angle_deg)
        params = {
            "kind": kind,
            "length": length,
            "width": width,
            "height": height,
            "radius": radius,
            "radius2": radius2,
            "angle": angle,
            "dry_run": dry_run,
            "document": document,
        }
        if name:
            params["name"] = name
        if label:
            params["label"] = label
        if placement:
            params["placement"] = placement
        return call(bridge, "primitive.create", **params)
