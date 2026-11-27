"""Sketcher tools."""
from __future__ import annotations

from .common import call


def register(mcp, bridge) -> None:
    @mcp.tool()
    def freecad_sketch_create(
        body: str | None = None,
        name: str | None = None,
        label: str | None = None,
        plane: str = "XY",
        offset: float = 0.0,
        dry_run: bool = False,
        document: str | None = None,
    ) -> dict:
        """Create a sketch attached to a PartDesign body's base plane.

        plane: XY, XZ or YZ. offset moves the sketch along the plane normal (mm).
        If body is omitted the first PartDesign body is used, or one is created.
        """
        return call(
            bridge,
            "sketch.create",
            body=body,
            name=name,
            label=label,
            plane=plane,
            offset=offset,
            dry_run=dry_run,
            document=document,
        )

    @mcp.tool()
    def freecad_sketch_add_geometry(
        sketch: str,
        geometry: list[dict],
        dry_run: bool = False,
        document: str | None = None,
    ) -> dict:
        """Add geometry to a sketch. Coordinates are in the sketch plane (mm).

        Each item is one of:
        - {"type":"line","start":[x,y],"end":[x,y]}
        - {"type":"circle","center":[x,y],"radius":5}
        - {"type":"arc","center":[x,y],"radius":5,"start_angle_deg":0,"end_angle_deg":90}
        - {"type":"point","point":[x,y]}
        - {"type":"rectangle","corner1":[x1,y1],"corner2":[x2,y2]}
          (adds coincident, horizontal and vertical constraints automatically)
        - {"type":"polyline","points":[[x,y],...],"closed":true}
        """
        return call(
            bridge,
            "sketch.add_geometry",
            sketch=sketch,
            geometry=geometry,
            dry_run=dry_run,
            document=document,
        )

    @mcp.tool()
    def freecad_sketch_add_constraint(
        sketch: str,
        constraints: list[dict],
        dry_run: bool = False,
        document: str | None = None,
    ) -> dict:
        """Add constraints to a sketch.

        Supported types:
        - coincident: geometry1, point1, geometry2, point2
        - horizontal / vertical / block: geometry
        - equal / parallel / perpendicular / tangent: geometry1, geometry2
        - radius / diameter: geometry, value
        - distance: geometry, value (line length) OR geometry1, point1, geometry2, point2, value
        - distance_x / distance_y: geometry1, point1, value OR geometry1, point1, geometry2, point2, value
        - angle: geometry1, geometry2, angle_deg
        Geometry and point indexes are zero-based geometry indexes and 1-based point indexes.
        """
        return call(
            bridge,
            "sketch.add_constraint",
            sketch=sketch,
            constraints=constraints,
            dry_run=dry_run,
            document=document,
        )

    @mcp.tool()
    def freecad_sketch_validate(sketch: str, document: str | None = None) -> dict:
        """Solve a sketch and return constraint/geometry counts and the fully-constrained state."""
        return call(bridge, "sketch.validate", sketch=sketch, document=document)

    @mcp.tool()
    def freecad_sketch_summary(sketch: str, document: str | None = None) -> dict:
        """Return a sketch's placement, attachment, geometry types and solve status."""
        return call(bridge, "sketch.summary", sketch=sketch, document=document)
