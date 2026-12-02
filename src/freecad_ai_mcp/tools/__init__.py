"""MCP tool registry."""
from __future__ import annotations

from . import (
    assembly_tools,
    bridge_tools,
    document_tools,
    drawing_tools,
    dxf_tools,
    model_tools,
)

MODULES = [bridge_tools, document_tools, model_tools, assembly_tools, drawing_tools, dxf_tools]
