"""FeatureSpec compiler (Phase 2, prismatic only).

Pipeline (see docs/schemas/feature_spec.md section 4):

1. :mod:`schema` -- JSON Schema validation, no FreeCAD import.
2. :mod:`selectors` -- semantic selector parsing and resolution, no FreeCAD import.
3. :mod:`feasibility` -- geometry sanity checks, no FreeCAD import.
4. :mod:`plan` -- normalised build plan and bridge payload.

Nothing in this package imports FreeCAD: the compiler runs inside the MCP server
process, the bridge only executes the produced payload.
"""
from __future__ import annotations

from .plan import CompileError, Plan, compile_spec
from .schema import load_schema, validate_feature_spec
from .selectors import ModelContext, SelectorError, parse_selector, resolve_selector

__all__ = [
    "CompileError",
    "ModelContext",
    "Plan",
    "SelectorError",
    "compile_spec",
    "load_schema",
    "parse_selector",
    "resolve_selector",
    "validate_feature_spec",
]
