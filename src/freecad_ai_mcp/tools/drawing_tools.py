"""Declarative TechDraw drawing tools: drawing_create/export/inspect.

The MCP server validates a DrawingSpec, asks the bridge for the source bbox,
chooses an ISO 5455 scale and layout in pure Python, then executes TechDraw
page/view creation through the bridge. PDF/SVG export requires the GUI backend
on this FreeCAD build; headless returns GUI_REQUIRED.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from mcp.shared.exceptions import MCPError

from ..bridge.protocol import INVALID_PARAMS
from ..compiler.drawing_plan import DrawingCompileError, compile_drawing
from ..compiler.drawing_schema import validate_drawing_spec
from .common import call

_OUTPUT_FORMATS = ("pdf", "svg", "dxf")


def _compile(spec: dict[str, Any], *, geometry: dict | None = None, document: str | None = None):
    try:
        return compile_drawing(spec, geometry=geometry, document=document)
    except DrawingCompileError as exc:
        data = exc.as_dict()
        data["retryable"] = exc.retryable
        raise MCPError(INVALID_PARAMS, exc.message, data) from exc


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _bridge_call(bridge, method: str, *, next_actions: list[str], **params: Any) -> dict:
    result = call(bridge, method, next_actions=next_actions, **params)
    if not result.get("ok", True):
        raise MCPError(
            INVALID_PARAMS,
            f"Bridge method {method} failed.",
            {"retryable": True, "details": result.get("data")},
        )
    return result


def _merge_warnings(result: dict, warnings: list[str]) -> dict:
    result["warnings"] = _dedupe(list(result.get("warnings") or []) + list(warnings or []))
    return result


def _validate(spec: Any) -> None:
    if not isinstance(spec, dict):
        raise MCPError(
            INVALID_PARAMS,
            "spec must be a DrawingSpec object.",
            {"retryable": False, "suggestion": "Read resource schema://drawing for the exact shape."},
        )
    errors = validate_drawing_spec(spec)
    if errors:
        raise MCPError(
            INVALID_PARAMS,
            "DrawingSpec failed JSON Schema validation.",
            {
                "code": "DRAWING_SCHEMA_INVALID",
                "retryable": False,
                "details": errors[:10],
                "hint": "Read resource schema://drawing for the exact shape.",
            },
        )


def _prepare(spec: dict[str, Any], bridge, document: str | None, *, dry_run: bool = False):
    _validate(spec)
    # Validate output/scale/position before any bridge call. For scale=auto this
    # produces a deferred plan (selected_scale="auto"); the geometry pass below
    # resolves it for execution.
    plan = _compile(spec, document=document)
    if dry_run:
        return plan, None
    geometry_envelope = _bridge_call(
        bridge,
        "drawing.geometry",
        next_actions=[],
        source=spec["source"],
        document=document,
    )
    data = geometry_envelope.get("data") or {}
    size = data.get("size") or (data.get("bbox") or {}).get("size")
    plan = _compile(
        spec,
        geometry={"size": size, "bbox": data.get("bbox")},
        document=document,
    )
    plan.warnings = _dedupe(list(plan.warnings) + list(geometry_envelope.get("warnings") or []))
    return plan, geometry_envelope


def register(mcp, bridge) -> None:
    @mcp.tool()
    def drawing_create(spec: dict[str, Any], document: str | None = None, dry_run: bool = False) -> dict:
        """Compile a DrawingSpec and create TechDraw page + views.

        Input:
          - spec: a DrawingSpec object (see resource schema://drawing). Source is an existing
            part Body/Feature or an assembly container; views use semantic directions
            (front, top, right, left, rear, bottom, isometric); scale is auto or an ISO 5455
            ratio; dimensions is none/auto/explicit; explicit requires dimension_requests
            [{view, kind, all}] (kind: longest/length/width/diameter/radius/chain); output
            declares pdf/svg/dxf and path.
          - document: optional document Name; defaults to the active document.
          - dry_run: when true the spec is compiled and returned without touching FreeCAD.
        Preconditions: the source object exists and has a valid shape bbox; bridge reachable.
        Pipeline: JSON Schema validation, bridge bbox inspection, ISO scale selection, grid
        layout, then TechDraw page/template/view creation and GUI dimension application.
        Returns: the standard MCP envelope with data {page, views, selected_scale,
        scale_source, dimensioning, dimensions_applied, dimensions_detail, features_uncovered,
        output}.
        Typical failures: DRAWING_SCHEMA_INVALID, DRAWING_SCALE_OVERFLOW, DRAWING_OUTPUT_EXTENSION,
        DRAWING_DIMENSION_REQUEST_INVALID, DRAWING_DIMENSION_VIEW_UNKNOWN, NOT_FOUND,
        CONNECTION_FAILED.
        Dimensions are best-effort and report partial coverage; complete dimensioning is never claimed.
        """
        plan, _geometry = _prepare(spec, bridge, document, dry_run=dry_run)
        if dry_run:
            return {
                "ok": True,
                "objects_created": [],
                "objects_modified": [],
                "warnings": list(plan.warnings),
                "next_actions": ["drawing_create"],
                "data": {
                    "dry_run": True,
                    "plan": plan.summary(),
                    "payload": plan.payload(document),
                },
            }
        result = _bridge_call(
            bridge,
            "drawing.create",
            next_actions=["drawing_export", "drawing_inspect"],
            payload=plan.payload(document),
        )
        return _merge_warnings(result, plan.warnings)

    @mcp.tool()
    def drawing_export(
        page: str,
        format: str,
        path: str,
        document: str | None = None,
        overwrite: bool = False,
    ) -> dict:
        """Export a TechDraw page as PDF, SVG or DXF.

        Input:
          - page: TechDraw page Name returned by drawing_create/drawing_inspect.
          - format: pdf, svg or dxf; must match the path extension.
          - path: absolute output file path (parent directories are created).
          - document: optional document Name; defaults to the active document.
          - overwrite: replace an existing file when true (default false).
        Preconditions: drawing_create created the page; PDF/SVG additionally require the
        GUI backend because TechDrawGui supplies the exporter on this FreeCAD build.
        Returns: the standard MCP envelope with data {page, format, path, bytes}; warnings
        may include VIEW_GEOMETRY_UNAVAILABLE for a headless DXF export.
        Typical failures: NOT_FOUND, CONFLICT (file exists), GUI_REQUIRED (PDF/SVG headless),
        OPERATION_FAILED (empty output), CONNECTION_FAILED.
        """
        fmt = str(format or "").lower()
        if fmt not in _OUTPUT_FORMATS:
            raise MCPError(
                INVALID_PARAMS,
                f"Unsupported export format {format!r}.",
                {"retryable": False, "allowed": list(_OUTPUT_FORMATS)},
            )
        if Path(path).suffix.lower().lstrip(".") != fmt:
            raise MCPError(
                INVALID_PARAMS,
                f"Path extension {Path(path).suffix!r} does not match format {fmt!r}.",
                {"retryable": False, "suggestion": f"Use a path ending in .{fmt}."},
            )
        return _bridge_call(
            bridge,
            "drawing.export",
            next_actions=["drawing_inspect"],
            page=page,
            format=fmt,
            path=path,
            document=document,
            overwrite=overwrite,
        )

    @mcp.tool()
    def drawing_inspect(page: str | None = None, document: str | None = None) -> dict:
        """Report TechDraw pages, views, scales, dimensions and exported files.

        Input:
          - page: optional page Name; when omitted all pages in the document are returned.
          - document: optional document Name; defaults to the active document.
        Preconditions: a document is open.
        Returns: the standard MCP envelope with data {document, pages[{name,label,template,
        scale,source,dimensioning,output,last_export,views,dimensions}]}.
        Typical failures: NO_DOCUMENT, NOT_FOUND (page), CONNECTION_FAILED.
        """
        return _bridge_call(
            bridge,
            "drawing.inspect",
            next_actions=["drawing_create", "drawing_export"],
            page=page,
            document=document,
        )

