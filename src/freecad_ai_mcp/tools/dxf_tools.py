"""Phase 12 DXF tools: analyze a drawing, then import it as a prismatic Body."""
from __future__ import annotations

from mcp.shared.exceptions import MCPError

from ..bridge.protocol import INVALID_PARAMS
from ..compiler.plan import CompileError, compile_spec
from ..dxf_import import DxfImportError, analyze_dxf, build_feature_spec
from .common import call

_NEXT_ACTIONS = ["drawing_import", "model_inspect"]


def _raise_import_error(exc: DxfImportError) -> None:
    data = exc.as_dict()
    data["retryable"] = exc.code in {"DXF_DEPENDENCY_MISSING", "DXF_PARSE_FAILED"}
    raise MCPError(INVALID_PARAMS, exc.message, data) from exc


def _raise_compile_error(exc: CompileError) -> None:
    data = exc.as_dict()
    data["retryable"] = False
    raise MCPError(INVALID_PARAMS, exc.message, data) from exc


def register(mcp, bridge) -> None:
    @mcp.tool()
    def drawing_analyze(
        path: str,
        units: str = "auto",
        scale: float = 1.0,
        layer: str | None = None,
        tolerance: float = 0.01,
        include_preview: bool = True,
    ) -> dict:
        """Analyze a 2D DXF without modifying FreeCAD.

        Input:
          - path: absolute path to a .dxf file.
          - units: auto (header), mm, cm, m, in, inch or ft.
          - scale: additional scale factor; 1.0 preserves drawing units.
          - layer: optional exact DXF layer name to isolate one part.
          - tolerance: endpoint chaining tolerance in mm.
          - include_preview: include a small SVG preview of the outer profile/holes.
        Preconditions: the file exists and the optional ``ezdxf`` dependency is installed.
        Returns: the standard MCP envelope with data {units, bbox, outer, holes, layers,
        warnings, preview_svg?}. No document is created.
        Typical failures: DXF_NOT_FOUND, DXF_PARSE_FAILED, DXF_OPEN_PROFILE,
        DXF_MULTIPLE_OUTER_PROFILES, DXF_NESTED_ISLANDS.
        """
        try:
            analysis = analyze_dxf(
                path,
                units=units,
                scale=scale,
                layer=layer,
                tolerance=tolerance,
                include_preview=include_preview,
            )
        except DxfImportError as exc:
            _raise_import_error(exc)
            raise  # pragma: no cover - _raise_import_error always raises
        return {
            "ok": True,
            "objects_created": [],
            "objects_modified": [],
            "warnings": list(analysis.warnings),
            "next_actions": ["drawing_import"],
            "data": analysis.to_dict(include_preview=include_preview),
        }

    @mcp.tool()
    def drawing_import(
        path: str,
        height: float = 10.0,
        units: str = "auto",
        scale: float = 1.0,
        layer: str | None = None,
        tolerance: float = 0.01,
        name: str | None = None,
        document: str | None = None,
        dry_run: bool = False,
    ) -> dict:
        """Import one closed DXF profile and extrude it as a PartDesign Body.

        Input:
          - path: absolute path to a .dxf file.
          - height: extrusion height in mm (>0).
          - units: auto (header), mm, cm, m, in, inch or ft.
          - scale: additional scale factor.
          - layer: optional DXF layer to isolate one part.
          - tolerance: endpoint chaining tolerance in mm.
          - name: optional ASCII-safe Body/output name; defaults to the file stem.
          - document: optional existing document Name; a new document is created otherwise.
          - dry_run: compile only and return the FeatureSpec/payload without touching FreeCAD.
        Preconditions: exactly one closed outer profile plus optional holes; ezdxf installed.
        Returns: the standard MCP envelope with data {analysis, feature_spec, plan, payload}
        for dry_run, or the model_create result plus analysis/feature_spec for a real import.
        Typical failures: DXF_OPEN_PROFILE, DXF_MULTIPLE_OUTER_PROFILES, DXF_NESTED_ISLANDS,
        SCHEMA_INVALID, WIRE_NOT_CLOSED, CONNECTION_FAILED.
        """
        try:
            analysis = analyze_dxf(
                path,
                units=units,
                scale=scale,
                layer=layer,
                tolerance=tolerance,
                include_preview=False,
            )
            spec = build_feature_spec(analysis, height=height, name=name)
            plan = compile_spec(spec, document=document)
        except DxfImportError as exc:
            _raise_import_error(exc)
            raise  # pragma: no cover
        except CompileError as exc:
            _raise_compile_error(exc)
            raise  # pragma: no cover

        warnings = list(analysis.warnings) + list(plan.warnings)
        if dry_run:
            return {
                "ok": True,
                "objects_created": [],
                "objects_modified": [],
                "warnings": warnings,
                "next_actions": ["drawing_import"],
                "data": {
                    "dry_run": True,
                    "analysis": analysis.to_dict(include_preview=False),
                    "feature_spec": spec,
                    "plan": plan.summary(),
                    "payload": plan.payload(document),
                },
            }

        result = call(
            bridge,
            "model.create",
            payload=plan.payload(document),
            next_actions=["model_inspect"],
        )
        result["warnings"] = warnings
        result.setdefault("data", {})
        result["data"]["analysis"] = analysis.to_dict(include_preview=False)
        result["data"]["feature_spec"] = spec
        result["data"]["plan"] = plan.summary()
        return result
