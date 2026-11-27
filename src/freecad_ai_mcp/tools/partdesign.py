"""PartDesign tools."""
from __future__ import annotations

from .common import call


def register(mcp, bridge) -> None:
    @mcp.tool()
    def freecad_body_create(name: str | None = None, label: str | None = None, dry_run: bool = False, document: str | None = None) -> dict:
        """Create a PartDesign body. Bodies own sketches and additive/subtractive features."""
        return call(bridge, "body.create", name=name, label=label, dry_run=dry_run, document=document)

    @mcp.tool()
    def freecad_partdesign_pad(
        sketch: str,
        length: float = 10.0,
        symmetric: bool = False,
        reversed: bool = False,
        midplane: bool = False,
        name: str | None = None,
        dry_run: bool = False,
        document: str | None = None,
    ) -> dict:
        """Pad a closed sketch into a solid. symmetric pads both sides; reversed flips the direction."""
        return call(
            bridge,
            "partdesign.pad",
            sketch=sketch,
            length=length,
            symmetric=symmetric,
            reversed=reversed,
            midplane=midplane,
            name=name,
            dry_run=dry_run,
            document=document,
        )

    @mcp.tool()
    def freecad_partdesign_pocket(
        sketch: str,
        length: float = 10.0,
        symmetric: bool = False,
        reversed: bool = False,
        midplane: bool = False,
        name: str | None = None,
        dry_run: bool = False,
        document: str | None = None,
    ) -> dict:
        """Cut a pocket from the body using a sketch as the profile."""
        return call(
            bridge,
            "partdesign.pocket",
            sketch=sketch,
            length=length,
            symmetric=symmetric,
            reversed=reversed,
            midplane=midplane,
            name=name,
            dry_run=dry_run,
            document=document,
        )

    @mcp.tool()
    def freecad_partdesign_fillet(
        base: str,
        edges: list[int],
        radius: float = 1.0,
        name: str | None = None,
        dry_run: bool = False,
        document: str | None = None,
    ) -> dict:
        """Fillet edges of a PartDesign feature. edges are 1-based edge numbers."""
        return call(
            bridge,
            "partdesign.fillet",
            base=base,
            edges=edges,
            radius=radius,
            name=name,
            dry_run=dry_run,
            document=document,
        )

    @mcp.tool()
    def freecad_partdesign_chamfer(
        base: str,
        edges: list[int],
        size: float = 1.0,
        name: str | None = None,
        dry_run: bool = False,
        document: str | None = None,
    ) -> dict:
        """Chamfer edges of a PartDesign feature. edges are 1-based edge numbers."""
        return call(
            bridge,
            "partdesign.chamfer",
            base=base,
            edges=edges,
            size=size,
            name=name,
            dry_run=dry_run,
            document=document,
        )
