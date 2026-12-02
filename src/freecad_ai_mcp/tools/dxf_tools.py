"""Phase 12 DXF tools: analyze a drawing, then import it as a prismatic Body."""
from __future__ import annotations

from pathlib import Path

from mcp.shared.exceptions import MCPError

from ..bridge.protocol import INVALID_PARAMS
from ..compiler.plan import CompileError, compile_spec
from ..dxf_import import DxfImportError, analyze_dxf, build_feature_specs
from ..pdf_import import analyze_pdf
from ..svg_import import analyze_svg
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


def _analyze_drawing(
    path: str,
    *,
    units: str,
    scale: float,
    layer: str | None,
    tolerance: float,
    include_preview: bool,
    page: int = 1,
    min_area: float = 0.0,
    color: str | None = None,
    min_width: float = 0.0,
    max_width: float | None = None,
):
    suffix = Path(path).expanduser().suffix.lower()
    if suffix == ".dxf":
        return analyze_dxf(
            path,
            units=units,
            scale=scale,
            layer=layer,
            tolerance=tolerance,
            include_preview=include_preview,
        )
    if suffix == ".svg":
        if str(units).strip().lower() not in {"auto", "mm"}:
            raise DxfImportError(
                "SVG_UNITS_INVALID",
                "SVG import uses physical mm derived from the SVG viewport; use units='mm' or 'auto'.",
            )
        return analyze_svg(
            path,
            scale=scale,
            tolerance=tolerance,
            include_preview=include_preview,
            layer=layer,
        )
    if suffix == ".pdf":
        if str(units).strip().lower() not in {"auto", "mm"}:
            raise DxfImportError(
                "PDF_UNITS_INVALID",
                "PDF import uses physical mm derived from PDF points; use units='mm' or 'auto'.",
            )
        if layer:
            raise DxfImportError(
                "PDF_LAYER_UNSUPPORTED",
                "PDF layer filtering is not implemented; remove 'layer'.",
            )
        return analyze_pdf(
            path,
            page=page,
            scale=scale,
            tolerance=tolerance,
            min_area=min_area,
            color=color,
            min_width=min_width,
            max_width=max_width,
            include_preview=include_preview,
        )
    raise DxfImportError(
        "VECTOR_FORMAT_UNSUPPORTED",
        f"Unsupported drawing extension {suffix or '<none>'}; expected .dxf or .svg.",
    )


def register(mcp, bridge) -> None:
    @mcp.tool()
    def drawing_analyze(
        path: str,
        units: str = "auto",
        scale: float = 1.0,
        layer: str | None = None,
        tolerance: float = 0.01,
        page: int = 1,
        min_area: float = 0.0,
        color: str | None = None,
        min_width: float = 0.0,
        max_width: float | None = None,
        include_preview: bool = True,
    ) -> dict:
        """Analyze a DXF, SVG or vector PDF drawing without modifying FreeCAD.

        Input:
          - path: absolute path to a .dxf, .svg or .pdf file.
          - units: auto (header), mm, cm, m, in, inch or ft; SVG/PDF require auto/mm.
          - scale: additional scale factor; 1.0 preserves drawing units.
          - layer: optional exact DXF layer name to isolate one part.
          - tolerance: endpoint chaining tolerance in mm.
          - page: 1-based PDF page (ignored for DXF/SVG).
          - min_area: ignore closed PDF/SVG loops below this mm^2 area.
          - color: optional PDF stroke/fill color as 6-digit hex, e.g. '000000'.
          - min_width/max_width: optional PDF drawing line-width filter.
          - include_preview: include a small SVG preview of the outer profiles/holes.
        Preconditions: file exists; ezdxf for DXF, svgelements for SVG, pymupdf for PDF.
        Returns: the standard MCP envelope with data {profile_count, profiles, units, bbox,
        layers, warnings, preview_svg?}. No document is created.
        Typical failures: DXF_NOT_FOUND, DXF_PARSE_FAILED, DXF_OPEN_PROFILE,
        DXF_NESTED_ISLANDS, SVG_NO_CLOSED_PROFILE, PDF_NO_VECTOR_GEOMETRY.
        """
        try:
            analysis = _analyze_drawing(
                path,
                units=units,
                scale=scale,
                layer=layer,
                tolerance=tolerance,
                page=page,
                min_area=min_area,
                color=color,
                min_width=min_width,
                max_width=max_width,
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
        page: int = 1,
        min_area: float = 0.0,
        color: str | None = None,
        min_width: float = 0.0,
        max_width: float | None = None,
        name: str | None = None,
        profiles: str = "all",
        heights: list[float] | None = None,
        document: str | None = None,
        dry_run: bool = False,
    ) -> dict:
        """Import closed DXF/SVG/PDF profiles and extrude them as PartDesign Bodies.

        Input:
          - path: absolute path to a .dxf, .svg or .pdf file.
          - height: default extrusion height in mm (>0).
          - units: auto (header), mm, cm, m, in, inch or ft; SVG/PDF require auto/mm.
          - scale: additional scale factor.
          - layer: optional DXF layer to isolate one part.
          - tolerance: endpoint chaining tolerance in mm.
          - page: 1-based PDF page (ignored for DXF/SVG).
          - min_area: ignore closed PDF/SVG loops below this mm^2 area.
          - color: optional PDF stroke/fill color as 6-digit hex.
          - min_width/max_width: optional PDF drawing line-width filter.
          - name: optional ASCII-safe Body/output name; defaults to the file stem.
          - profiles: 'all' imports every independent outer profile; 'first' keeps one.
          - heights: optional per-profile extrusion heights, aligned with selected profiles.
          - document: optional existing document Name; a new document is created otherwise.
          - dry_run: compile only and return FeatureSpecs/payloads without touching FreeCAD.
        Preconditions: at least one closed outer profile; matching optional dependency installed.
        Returns: the standard MCP envelope with data {analysis, feature_specs, plans, payloads}
        for dry_run, or created model results plus analysis/feature_specs for a real import.
        With multiple profiles, names get _01/_02 suffixes and one Body is created per profile.
        Typical failures: DXF_OPEN_PROFILE, DXF_NESTED_ISLANDS, DXF_ORPHAN_HOLE,
        SVG_NO_CLOSED_PROFILE, PDF_NO_VECTOR_GEOMETRY, SCHEMA_INVALID, WIRE_NOT_CLOSED.
        """
        try:
            analysis = _analyze_drawing(
                path,
                units=units,
                scale=scale,
                layer=layer,
                tolerance=tolerance,
                page=page,
                min_area=min_area,
                color=color,
                min_width=min_width,
                max_width=max_width,
                include_preview=False,
            )
            specs = build_feature_specs(
                analysis,
                height=height,
                name=name,
                profiles=profiles,
                heights=heights,
            )
            plans = [compile_spec(spec, document=document) for spec in specs]
        except DxfImportError as exc:
            _raise_import_error(exc)
            raise  # pragma: no cover
        except CompileError as exc:
            _raise_compile_error(exc)
            raise  # pragma: no cover

        warnings = list(analysis.warnings)
        for plan in plans:
            warnings.extend(plan.warnings)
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
                    "feature_specs": specs,
                    "feature_spec": specs[0],
                    "plans": [plan.summary() for plan in plans],
                    "plan": plans[0].summary(),
                    "payloads": [plan.payload(document) for plan in plans],
                    "payload": plans[0].payload(document),
                },
            }

        document_name = document
        created: list[dict] = []
        for plan in plans:
            result = call(
                bridge,
                "model.create",
                payload=plan.payload(document_name),
                next_actions=["model_inspect"],
            )
            created.append(result)
            if document_name is None:
                document_name = (result.get("data") or {}).get("document", {}).get("name")

        objects_created: list[str] = []
        objects_modified: list[str] = []
        for result in created:
            objects_created.extend(result.get("objects_created") or [])
            objects_modified.extend(result.get("objects_modified") or [])
        data = {
            "analysis": analysis.to_dict(include_preview=False),
            "feature_specs": specs,
            "plans": [plan.summary() for plan in plans],
            "objects": [result.get("data") or {} for result in created],
        }
        if len(created) == 1:
            # Preserve the Phase 12 single-profile envelope keys.
            data.update(created[0].get("data") or {})
            data["feature_spec"] = specs[0]
            data["plan"] = plans[0].summary()
        return {
            "ok": all(bool(result.get("ok", True)) for result in created),
            "objects_created": objects_created,
            "objects_modified": objects_modified,
            "warnings": warnings,
            "next_actions": ["model_inspect"],
            "data": data,
        }
