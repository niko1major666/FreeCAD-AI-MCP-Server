"""MCP Resources: architecture spec, bridge contract and subdomain schemas."""
from __future__ import annotations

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
