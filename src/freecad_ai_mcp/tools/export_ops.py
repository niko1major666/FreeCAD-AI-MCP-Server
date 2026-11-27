"""Import and export tools."""
from __future__ import annotations

from .common import call


def register(mcp, bridge) -> None:
    @mcp.tool()
    def freecad_export(
        path: str,
        objects: list[str] | None = None,
        overwrite: bool = False,
        document: str | None = None,
    ) -> dict:
        """Export shape objects to an absolute path.

        Supported extensions: .step/.stp, .iges/.igs, .brep, .stl, .obj, .fcstd.
        STL/OBJ use the Mesh exporter, STEP/IGES/BREP use Import, FCStd saves the document.
        If objects is omitted, every object with a shape is exported.
        Existing files require overwrite=true.
        """
        return call(bridge, "export.file", path=path, objects=objects, overwrite=overwrite, document=document)

    @mcp.tool()
    def freecad_import(path: str, dry_run: bool = False, document: str | None = None) -> dict:
        """Import a STEP/IGES/BREP/STL/OBJ file into the active document."""
        return call(bridge, "import.file", path=path, dry_run=dry_run, document=document)
