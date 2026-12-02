"""MCP Resources: architecture, bridge contract, schemas, errors and examples."""
from __future__ import annotations

import json
from importlib import resources as importlib_resources
from pathlib import Path


def _read_doc(relative: str, packaged: str) -> str:
    for path in (Path(__file__).resolve().parents[2] / relative, Path.cwd() / relative):
        if path.exists():
            return path.read_text(encoding="utf-8")
    try:
        return importlib_resources.files("freecad_ai_mcp").joinpath("resources_data", packaged).read_text(encoding="utf-8")
    except Exception:
        return f"Resource not found: {relative}. Expected at the repository root or packaged as resources_data/{packaged}."


def _read_examples_specs() -> str:
    folder = Path(__file__).resolve().parents[2] / "examples" / "specs"
    if folder.is_dir():
        payload = {
            path.stem: json.loads(path.read_text(encoding="utf-8"))
            for path in sorted(folder.glob("*.json"))
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)
    try:
        return importlib_resources.files("freecad_ai_mcp").joinpath(
            "resources_data", "examples_specs.json"
        ).read_text(encoding="utf-8")
    except Exception:
        return "{}"




def register(mcp) -> None:
    @mcp.resource(
        "docs://architecture-prompt",
        name="Architecture specification",
        description="The phase-gated architecture specification for this project.",
        mime_type="text/markdown",
    )
    def architecture_prompt() -> str:
        return _read_doc("docs/ARCHITECTURE_PROMPT.md", "architecture_prompt.md")

    @mcp.resource(
        "docs://bridge-contract",
        name="Bridge contract",
        description="Transport, authentication, methods and error codes for the FreeCAD bridge.",
        mime_type="text/markdown",
    )
    def bridge_contract() -> str:
        return _read_doc("docs/bridge-contract.md", "bridge_contract.md")

    @mcp.resource(
        "schema://feature",
        name="FeatureSpec",
        description="Declarative feature modeling schema (Phase 2 compiler).",
        mime_type="text/markdown",
    )
    def feature_schema() -> str:
        return _read_doc("docs/schemas/feature_spec.md", "feature_spec.md")

    @mcp.resource(
        "schema://assembly",
        name="AssemblySpec",
        description="Declarative assembly schema (Phase 3 compiler).",
        mime_type="text/markdown",
    )
    def assembly_schema() -> str:
        return _read_doc("docs/schemas/assembly_spec.md", "assembly_spec.md")

    @mcp.resource(
        "schema://drawing",
        name="DrawingSpec",
        description="Declarative TechDraw schema (Phase 4 compiler).",
        mime_type="text/markdown",
    )
    def drawing_schema() -> str:
        return _read_doc("docs/schemas/drawing_spec.md", "drawing_spec.md")

    @mcp.resource(
        "docs://drawing-import",
        name="DXF drawing import",
        description="Phase 12 single-view DXF to prismatic 3D import contract and limitations.",
        mime_type="text/markdown",
    )
    def drawing_import_doc() -> str:
        return _read_doc("docs/drawing_import.md", "drawing_import.md")

    @mcp.resource(
        "docs://error-codes",
        name="Error codes",
        description="Actionable mapping from MCP/bridge error codes to fixes.",
        mime_type="text/markdown",
    )
    def error_codes() -> str:
        return _read_doc("docs/ERRORS.md", "error_codes.md")

    @mcp.resource(
        "examples://readme",
        name="Natural-language examples",
        description="Complete modeling, assembly, drawing and incremental-edit examples.",
        mime_type="text/markdown",
    )
    def examples_readme() -> str:
        return _read_doc("examples/README.md", "examples_readme.md")

    @mcp.resource(
        "examples://specs",
        name="Example specs",
        description="JSON FeatureSpec/AssemblySpec/DrawingSpec examples keyed by file stem.",
        mime_type="application/json",
    )
    def examples_specs() -> str:
        return _read_examples_specs()
