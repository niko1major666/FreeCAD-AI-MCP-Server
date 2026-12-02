"""MCP Prompts for common natural-language FreeCAD workflows.

Prompts are user-controlled templates: they tell the client LLM which resource
to read, which tools to call, and which constraints to preserve. They never
contain raw Face/Edge identifiers.
"""
from __future__ import annotations


def register(mcp) -> None:
    @mcp.prompt(
        name="model_plate",
        title="Model a prismatic plate",
        description="Create a plate with a central through hole using FeatureSpec.",
    )
    def model_plate(
        length: float = 100.0,
        width: float = 60.0,
        height: float = 12.0,
        hole_diameter: float = 8.5,
    ) -> str:
        return f"""Read resource schema://feature first, then create a prismatic part.

Task: a {length} x {width} x {height} mm plate with a centered Ø{hole_diameter} mm through hole.
Use one FeatureSpec:
- name/base_profile: rectangle width={length}, height={width}, plane XY
- center_hole: circle radius={hole_diameter / 2.0}, plane XY, diameter constraint={hole_diameter}
- operations: pad length={height}; pocket through_all=true
Call model_create, then model_inspect and model_list. Report the Body name, shape validity,
bbox, and semantic selectors. Do not use raw Face/Edge indices.
If the bridge is not running, call bridge_ping and ask the user to start scripts\\start.ps1.
"""

    @mcp.prompt(
        name="modify_part",
        title="Incrementally modify a part",
        description="Translate a natural-language change into a model_modify patch.",
    )
    def modify_part(object: str = "plate", change: str = "increase height to 20 mm and hole to Ø12") -> str:
        return f"""Read resource schema://feature, then modify the existing PartDesign Body.

Target object: {object}
Requested change: {change}

Steps:
1. Call model_inspect on {object} and read data.model.feature_spec.
2. Translate the change into a model_modify patch:
   - height/depth -> parameters.height (syncs the first pad)
   - length/width -> parameters.length/width (syncs the first rectangle)
   - hole diameter/radius -> parameters.hole_diameter/hole_radius (syncs the first pocket circle)
   - structural changes -> explicit sketches/operations patches
3. Call model_modify; keep the Body Name/Placement stable.
4. Call model_inspect and report shape validity, bbox, volume and patch warnings.
Never invent a new object name; do not use raw topology.
"""

    @mcp.prompt(
        name="assembly_bracket",
        title="Assemble a bracket",
        description="Place a top part on a grounded base using native or placement backend.",
    )
    def assembly_bracket(base: str = "plate", top: str = "riser", backend: str = "native") -> str:
        return f"""Read resource schema://assembly, then assemble existing parts.

Base: {base} (grounded)
Top: {top}
Requested backend: {backend}

Steps:
1. Verify both objects exist with document_list/model_list.
2. Use a fixed mate from {base}:topmost_planar_face to {top}:bottommost_planar_face.
3. Call assembly_create:
   - backend='native' only for fixed/plane_coincident with offset=0, one grounded part,
     and resolved faces (it creates GroundedJoint + Fixed joint)
   - otherwise backend='placement'
4. Call assembly_inspect and assembly_solve; report parts, joints, placements, solver
   and native.moved. If native returns an actionable error, do not silently fall back.
5. Never expose Face/Edge references in your answer.
"""

    @mcp.prompt(
        name="drawing_part",
        title="Create a TechDraw drawing",
        description="Create A4/A3 views with ISO scale and export PDF/SVG/DXF.",
    )
    def drawing_part(
        source: str = "plate",
        template: str = "A4_landscape",
        format: str = "pdf",
    ) -> str:
        return f"""Read resource schema://drawing, then create and export a drawing.

Source: {source}
Template: {template}
Output format: {format}

Steps:
1. Call drawing_create with front/top/right views, scale='auto', dimensions='auto'.
2. Call drawing_export with a path ending in .{format}.
3. Call drawing_inspect and report selected_scale, dimensioning, dimensions_applied,
   features_uncovered, output and last_export.
PDF/SVG require the GUI bridge (scripts\\start_gui.ps1); if you receive GUI_REQUIRED,
tell the user to start it or choose DXF headless.
Never claim complete dimensioning: dimensions are best-effort and report partial coverage.
"""

    @mcp.prompt(
        name="drawing_to_3d",
        title="Import a DXF drawing as 3D",
        description="Analyze a single-view DXF, preview the profiles, then extrude a parametric Body.",
    )
    def drawing_to_3d(path: str, height: float = 10.0, units: str = "auto", layer: str = "") -> str:
        return f"""Read resource docs://drawing-import first, then import a DXF drawing.

Input:
- path: {path}
- height: {height} mm
- units: {units}
- layer: {layer or "all layers"}

Steps:
1. Call drawing_analyze with the path/units/layer. DXF, SVG, vector PDF and raster silhouettes
   are supported. Use page/clip/color/min_width for PDFs, layer=<path id> for SVG, and
   pixels_per_mm for images; use mode="line" and gap_close for white-background scans. Report units,
   bbox, hole_count, and any DXF_OPEN_PROFILE / DXF_NESTED_ISLANDS / SVG_NO_CLOSED_PROFILE /
   PDF_NO_MATCHING_GEOMETRY / IMAGE_NO_CONTOUR error.
2. Call drawing_import with dry_run=true and height={height}. By default profiles="all"
   creates one Body per independent outer profile; use profiles="first" only when the
   user explicitly wants one part. If the drawing has multiple thicknesses, pass
   heights=[...] aligned with data.profiles. Show the FeatureSpec summaries and warnings;
   do not create geometry before the user confirms.
3. After confirmation, call drawing_import with dry_run=false, then model_inspect.
4. Report Body name, shape validity, volume, bbox, and the fact that the result is a
   parametric PartDesign Body that can be changed with model_modify.
Never invent dimensions; if the DXF has multiple outer profiles, ask for a layer or split.
"""

    @mcp.prompt(
        name="natural_language_demo",
        title="End-to-end natural-language demo",
        description="Model, modify, assemble/export a part in one guided workflow.",
    )
    def natural_language_demo() -> str:
        return """Walk the user through the end-to-end demo in examples/README.md:

1. Model a 100x60x12 plate with Ø8.5 through hole (model_create).
2. Modify it to height 20 / hole Ø12 (model_modify) and confirm the Body identity.
3. Create a 20x20x30 riser and assemble it on the plate (assembly_create; native if supported).
4. Export an A4 landscape drawing (drawing_create + drawing_export; DXF headless or PDF in GUI).
5. Summarize object names, shape validity, bbox, solver/scale and output paths.

Read schema://feature, schema://assembly, schema://drawing and examples://readme as needed.
All inputs are semantic; never ask the user to provide raw Face/Edge indices.
"""
