"""Object property and deletion tools."""
from __future__ import annotations

from typing import Any

from .common import call


def register(mcp, bridge) -> None:
    @mcp.tool()
    def freecad_object_properties(name: str, document: str | None = None) -> dict:
        """List an object's properties, their types and current values."""
        return call(bridge, "object.properties", name=name, document=document)

    @mcp.tool()
    def freecad_object_set_property(
        name: str,
        property: str,
        value: Any,
        dry_run: bool = False,
        document: str | None = None,
    ) -> dict:
        """Set a safe property on an object.

        Allowed: Label, Placement, Visibility (GUI), and numeric/string/bool/quantity
        properties such as Length, Width, Height, Radius or Angle. Topology links
        (Shape, Base, Tool, Profile, Support) are rejected.
        """
        return call(
            bridge,
            "object.set_property",
            name=name,
            property=property,
            value=value,
            dry_run=dry_run,
            document=document,
        )

    @mcp.tool()
    def freecad_object_delete(
        name: str,
        confirm: bool = False,
        force: bool = False,
        dry_run: bool = False,
        document: str | None = None,
    ) -> dict:
        """Delete an object. Requires confirm=true; force=true also deletes objects with dependents."""
        return call(
            bridge,
            "object.delete",
            name=name,
            confirm=confirm,
            force=force,
            dry_run=dry_run,
            document=document,
        )
