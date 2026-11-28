"""Phase 4 TechDraw operations: drawing.geometry/create/export/inspect.

The MCP compiler chooses the ISO scale and layout from bridge-provided bbox
geometry. This module only executes the compiled payload with TechDraw objects.

PDF/SVG export uses ``TechDrawGui`` and therefore requires the GUI backend on
this FreeCAD build; headless returns ``GUI_REQUIRED`` instead of writing an empty
file. DXF export is available through ``TechDraw.writeDXFPage``.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import FreeCAD  # type: ignore
import TechDraw  # type: ignore

from .inspect_utils import shape_summary
from .protocol import (
    CONFLICT,
    GUI_REQUIRED,
    INVALID_PARAMS,
    NOT_FOUND,
    NO_DOCUMENT,
    OPERATION_FAILED,
    UNSUPPORTED,
    ProtocolError,
)
from .registry import method

_PAGE_TYPE = "TechDraw::DrawPage"
_TEMPLATE_TYPE = "TechDraw::DrawSVGTemplate"
_VIEW_TYPE = "TechDraw::DrawViewPart"
_DIMENSION_TYPE = "TechDraw::DrawViewDimension"
_JOINT_GROUP_TYPE = "Assembly::JointGroup"
_ASSEMBLY_TYPE = "Assembly::AssemblyObject"

_TEMPLATE_CANDIDATES = {
    "A4_landscape": (
        "A4_Landscape_TD.svg",
        "A4_Landscape_ISO5457_advanced.svg",
        "A4_Landscape_ISO5457_minimal.svg",
        "A4_Landscape_blank.svg",
    ),
    "A4_portrait": (
        "A4_Portrait_ISO5457_advanced.svg",
        "A4_Portrait_ISO5457_minimal.svg",
        "A4_Portrait_blank.svg",
    ),
    "A3_landscape": (
        "A3_Landscape_TD.svg",
        "A3_Landscape_ISO5457_advanced.svg",
        "A3_Landscape_ISO5457_minimal.svg",
        "A3_Landscape_blank.svg",
    ),
    "A3_portrait": (
        "A3_Portrait_CN_CLIP.svg",
        "A3_Portrait_CN_NO_CLIP.svg",
        "Portrait_A3.svg",
    ),
}
_OUTPUT_FORMATS = ("pdf", "svg", "dxf")
_PAGE_META = (
    ("MCPOutput", "Drawing output intent (JSON)"),
    ("MCPSource", "Drawing source object"),
    ("MCPScale", "Drawing selected ISO scale"),
    ("MCPDimensioning", "Dimension coverage state"),
    ("MCPDimensionsApplied", "Applied dimensions (JSON)"),
    ("MCPLastExport", "Last exported file (JSON)"),
)


def _fail(code: int, message: str, *, suggestion: str | None = None, retryable: bool = False, **extra: Any):
    data = dict(extra)
    if suggestion:
        data["suggestion"] = suggestion
    data["retryable"] = retryable
    raise ProtocolError(code, message, data)


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _vec(value: Any) -> list[float]:
    if value is None:
        return [0.0, 0.0, 0.0]
    if all(hasattr(value, attr) for attr in ("x", "y", "z")):
        return [round(float(value.x), 6), round(float(value.y), 6), round(float(value.z), 6)]
    return [round(float(value[0]), 6), round(float(value[1]), 6), round(float(value[2]), 6)]


def _num(value: Any):
    """Convert FreeCAD Quantity/float-like values for JSON."""
    if value is None:
        return None
    try:
        return round(float(value), 6)
    except Exception:
        try:
            return round(float(value.Value), 6)
        except Exception:
            return value


def _visible_edges(view, timeout: float = 2.0) -> list[Any]:
    """TechDraw computes visible edges asynchronously in GUI mode; wait briefly."""
    try:
        edges = list(view.getVisibleEdges() or [])
        if edges:
            return edges
    except Exception:
        pass
    if not bool(FreeCAD.GuiUp):
        return []
    try:
        import FreeCADGui  # type: ignore
    except Exception:
        return []
    deadline = time.time() + max(0.0, timeout)
    while time.time() < deadline:
        try:
            FreeCADGui.updateGui()
        except Exception:
            pass
        time.sleep(0.1)
        try:
            edges = list(view.getVisibleEdges() or [])
            if edges:
                return edges
        except Exception:
            pass
    return []


def _doc_info(doc) -> dict[str, Any]:
    active = FreeCAD.ActiveDocument.Name if FreeCAD.ActiveDocument else None
    return {
        "name": doc.Name,
        "label": doc.Label,
        "active": active,
        "object_count": len(doc.Objects),
    }


def _document(name: str | None = None):
    if name:
        doc = FreeCAD.getDocument(str(name))
        if doc is None:
            _fail(
                NOT_FOUND,
                f"Document not found: {name}",
                suggestion="Call document_list first and use a returned document Name.",
            )
        return doc
    doc = FreeCAD.ActiveDocument
    if doc is None:
        _fail(
            NO_DOCUMENT,
            "No active document. Open or create a document first.",
            suggestion="Call model_create or open a document before drawing_create.",
        )
    return doc


def _resolve_source(doc, source: str):
    obj = doc.getObject(str(source))
    if obj is not None:
        return obj
    matches = [item for item in doc.Objects if str(item.Label) == str(source)]
    if len(matches) == 1:
        return matches[0]
    available = ", ".join(sorted(item.Name for item in doc.Objects)[:30])
    _fail(
        NOT_FOUND,
        f"Drawing source {source!r} was not found in document {doc.Name!r}.",
        suggestion=f"Use an existing object Name/Label. Known objects: {available or '<none>'}.",
    )


def _unique_name(doc, base: str) -> str:
    name = base or "Object"
    index = 1
    while doc.getObject(name) is not None:
        index += 1
        name = f"{base}{index:03d}"
    return name


def _template_dir() -> Path:
    try:
        return Path(FreeCAD.getResourceDir()) / "Mod" / "TechDraw" / "Templates"
    except Exception:
        return Path(FreeCAD.getHomePath()) / "data" / "Mod" / "TechDraw" / "Templates"


def _template_path(template: str) -> Path:
    candidates = _TEMPLATE_CANDIDATES.get(template)
    if not candidates:
        _fail(
            UNSUPPORTED,
            f"Unknown drawing template {template!r}.",
            suggestion="Use A4_landscape, A4_portrait, A3_landscape or A3_portrait.",
        )
    folder = _template_dir()
    for filename in candidates:
        path = folder / filename
        if path.is_file():
            return path
    for filename in candidates:
        for path in folder.rglob(filename):
            if path.is_file():
                return path
    _fail(
        NOT_FOUND,
        f"No TechDraw template file found for {template!r}.",
        suggestion=f"Install the TechDraw templates under {folder}.",
        candidates=list(candidates),
        template_dir=str(folder),
    )
def _source_objects(doc, obj) -> list[Any]:
    if getattr(obj, "TypeId", "") == _ASSEMBLY_TYPE:
        children = [
            child
            for child in list(getattr(obj, "Group", []) or [])
            if getattr(child, "TypeId", "") != _JOINT_GROUP_TYPE
        ]
        if not children:
            _fail(
                CONFLICT,
                f"Assembly {obj.Name!r} has no member parts to draw.",
                suggestion="Call assembly_create with at least one part first.",
            )
        return children
    return [obj]


def _shape_bbox(objs: list[Any]) -> dict[str, Any] | None:
    bounds: list[list[float]] = []
    for obj in objs:
        try:
            shape = getattr(obj, "Shape", None)
            if shape is None or shape.isNull():
                continue
            bbox = shape.BoundBox
            if not bbox.isValid():
                continue
            bounds.append(
                [
                    float(bbox.XMin),
                    float(bbox.XMax),
                    float(bbox.YMin),
                    float(bbox.YMax),
                    float(bbox.ZMin),
                    float(bbox.ZMax),
                ]
            )
        except Exception:
            continue
    if not bounds:
        return None
    xmin = min(item[0] for item in bounds)
    xmax = max(item[1] for item in bounds)
    ymin = min(item[2] for item in bounds)
    ymax = max(item[3] for item in bounds)
    zmin = min(item[4] for item in bounds)
    zmax = max(item[5] for item in bounds)
    return {
        "x": [round(xmin, 6), round(xmax, 6)],
        "y": [round(ymin, 6), round(ymax, 6)],
        "z": [round(zmin, 6), round(zmax, 6)],
        "size": [round(xmax - xmin, 6), round(ymax - ymin, 6), round(zmax - zmin, 6)],
    }


def _source_features(objs: list[Any]) -> list[str]:
    names: list[str] = []
    for obj in objs:
        try:
            for child in list(getattr(obj, "Group", []) or []):
                if getattr(child, "TypeId", "") in {
                    "Sketcher::SketchObject",
                    "PartDesign::Pad",
                    "PartDesign::Pocket",
                    "PartDesign::Fillet",
                    "PartDesign::Chamfer",
                }:
                    names.append(child.Name)
        except Exception:
            continue
    return sorted(set(names))


def _load_json(obj, name: str, default: Any):
    try:
        raw = getattr(obj, name, None)
    except Exception:
        return default
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _write_page_meta(page, output: dict, source: str, scale: str, dimensioning: str, applied: list[str]) -> None:
    try:
        for name, description in _PAGE_META:
            if name not in list(getattr(page, "PropertiesList", []) or []):
                page.addProperty("App::PropertyString", name, "MCP", description)
        page.MCPOutput = json.dumps(output, ensure_ascii=False)
        page.MCPSource = source
        page.MCPScale = scale
        page.MCPDimensioning = dimensioning
        page.MCPDimensionsApplied = json.dumps(applied, ensure_ascii=False)
    except Exception as exc:
        _fail(
            OPERATION_FAILED,
            f"Could not store drawing metadata on {page.Name}: {exc}",
            suggestion="Use a FreeCAD build where TechDraw pages accept custom properties.",
        )


@method("drawing.geometry")
def drawing_geometry(ctx, params):
    doc = _document(params.get("document"))
    source = str(params.get("source") or "").strip()
    if not source:
        _fail(INVALID_PARAMS, "drawing.geometry requires a source object Name/Label.")
    obj = _resolve_source(doc, source)
    objs = _source_objects(doc, obj)
    bbox = _shape_bbox(objs)
    if bbox is None:
        _fail(
            OPERATION_FAILED,
            f"Source {obj.Name!r} has no valid shape bounding box.",
            suggestion="Use a Part::Feature, PartDesign::Body or an assembly with solid members.",
            source=obj.Name,
        )
    return {
        "ok": True,
        "document": _doc_info(doc),
        "source": {
            "name": obj.Name,
            "label": obj.Label,
            "type": obj.TypeId,
            "objects": [item.Name for item in objs],
            "features": _source_features(objs),
        },
        "bbox": bbox,
        "size": bbox["size"],
        "warnings": [],
        "objects_created": [],
        "objects_modified": [],
    }

def _all_edges(view) -> list:
    edges = []
    try:
        for index in range(256):
            try:
                edges.append(view.getEdgeByIndex(index))
            except Exception:
                break
    except Exception:
        return []
    return edges


def _curve_type(edge) -> str:
    try:
        return str(edge.Curve.TypeId)
    except Exception:
        return ""


def _add_dimension(
    doc,
    page,
    view,
    edge_index: int,
    dim_type: str,
    label: str,
    record: dict,
    created: list[str],
    applied: list[str],
    detail: list[dict],
    warnings: list[str],
) -> bool:
    try:
        dim = doc.addObject(_DIMENSION_TYPE, _unique_name(doc, f"{view.Name}_Dim"))
        page.addView(dim)
        dim.Type = dim_type
        dim.References2D = [(view, f"Edge{edge_index}")]
        dim.Label = label
        doc.recompute()
        state = list(getattr(dim, "State", []) or [])
        if "Up-to-date" not in state:
            warnings.append(f"DIMENSION_NOT_UPDATED:{view.Label}:{label}")
            doc.removeObject(dim.Name)
            return False
        try:
            text = dim.getText()
        except Exception:
            text = ""
        applied.append(label)
        detail.append({"view": record["type"], "kind": dim_type.lower(), "label": label, "text": text})
        record.setdefault("dimensions", []).append(
            {"name": dim.Name, "label": label, "text": text, "kind": dim_type.lower()}
        )
        created.append(dim.Name)
        return True
    except Exception as exc:
        warnings.append(f"DIMENSION_FAILED:{view.Label}:{label}:{exc}")
        return False


def _apply_dimensions(
    doc,
    page,
    view_records: list[dict],
    dimensions: str,
    requests: list[dict],
    features: list[str],
    warnings: list[str],
):
    if dimensions == "none":
        return "none", [], [], [], []
    applied: list[str] = []
    detail: list[dict] = []
    uncovered = sorted(set(features + ["all_model_features"]))
    dim_warnings: list[str] = []
    if not bool(FreeCAD.GuiUp):
        dim_warnings.append("DIMENSIONING_REQUIRES_GUI")
        return "partial", applied, uncovered, dim_warnings, detail
    created: list[str] = []
    for record in view_records:
        view = record["object"]
        _visible_edges(view)  # wait for TechDraw's async HLR projection
        edges = _all_edges(view)
        if not edges:
            dim_warnings.append(f"VIEW_GEOMETRY_UNAVAILABLE:{view.Label}")
            continue
        line_indices = [index for index, edge in enumerate(edges) if _curve_type(edge) == "Part::GeomLine"]
        circle_indices = [index for index, edge in enumerate(edges) if _curve_type(edge) == "Part::GeomCircle"]

        def add_line(kind_label: str, index: int):
            _add_dimension(
                doc, page, view, index, "Distance", f"{record['type']}_{kind_label}",
                record, created, applied, detail, dim_warnings,
            )

        def add_circle(kind: str, index: int):
            dim_type = "Diameter" if kind == "diameter" else "Radius"
            _add_dimension(
                doc, page, view, index, dim_type, f"{record['type']}_{kind}_{index}",
                record, created, applied, detail, dim_warnings,
            )

        if dimensions == "auto":
            if line_indices:
                longest = max(line_indices, key=lambda item: float(edges[item].Length))
                add_line("length", longest)
            for index in circle_indices:
                add_circle("diameter", index)
            continue

        for request in requests:
            if request.get("view") != record["type"]:
                continue
            kind = request.get("kind")
            all_edges = bool(request.get("all", True))
            if kind in {"longest", "length"} and line_indices:
                longest = max(line_indices, key=lambda item: float(edges[item].Length))
                add_line("length", longest)
            elif kind == "width" and line_indices:
                shortest = min(line_indices, key=lambda item: float(edges[item].Length))
                add_line("width", shortest)
            elif kind in {"diameter", "radius"} and circle_indices:
                targets = circle_indices if all_edges else circle_indices[:1]
                for index in targets:
                    add_circle(kind, index)
            elif kind == "chain" and line_indices:
                seen: set[float] = set()
                for index in line_indices:
                    length = round(float(edges[index].Length), 3)
                    if length in seen:
                        continue
                    seen.add(length)
                    add_line(f"chain_{len(seen)}", index)
                    if not all_edges:
                        break
            else:
                dim_warnings.append(f"DIMENSION_TARGET_UNAVAILABLE:{record['type']}:{kind}")
    if not applied:
        dim_warnings.append("DIMENSIONS_PARTIAL")
    return "partial", applied, uncovered, dim_warnings, detail


@method("drawing.create")
def drawing_create(ctx, params):
    payload = params.get("payload") or params
    if not isinstance(payload, dict):
        _fail(INVALID_PARAMS, "drawing.create expects a compiled payload object.")
    source = str(payload.get("source") or "").strip()
    template = str(payload.get("template") or "").strip()
    views_payload = payload.get("views") or []
    output = payload.get("output") or {}
    if not source:
        _fail(INVALID_PARAMS, "payload.source is required.")
    if not template:
        _fail(INVALID_PARAMS, "payload.template is required.")
    if not isinstance(views_payload, list) or not views_payload:
        _fail(INVALID_PARAMS, "payload.views must be a non-empty array.")
    if not isinstance(output, dict) or not output.get("format") or not output.get("path"):
        _fail(INVALID_PARAMS, "payload.output must contain format and path.")
    scale = str(payload.get("scale") or "")
    if not scale or scale == "auto":
        _fail(
            INVALID_PARAMS,
            "drawing.create requires a resolved ISO scale; scale='auto' cannot be executed.",
            suggestion="Call drawing_create through the MCP compiler so drawing.geometry resolves the scale.",
        )
    try:
        factor = float(payload.get("scale_factor") or 0.0)
    except Exception:
        factor = 0.0
    if factor <= 0:
        _fail(INVALID_PARAMS, "payload.scale_factor must be a positive number.")
    dimensions = str(payload.get("dimensions") or "auto")
    if dimensions not in ("auto", "none", "explicit"):
        _fail(INVALID_PARAMS, f"Unsupported dimensions mode {dimensions!r}.")

    doc = _document(payload.get("document"))
    source_obj = _resolve_source(doc, source)
    source_objects = _source_objects(doc, source_obj)
    template_path = _template_path(template)

    page_name = _unique_name(doc, str(payload.get("name") or "Drawing"))
    page = doc.addObject(_PAGE_TYPE, page_name)
    page.Label = f"{source_obj.Label} Drawing"
    template_obj = doc.addObject(_TEMPLATE_TYPE, _unique_name(doc, "DrawingTemplate"))
    template_obj.Template = str(template_path)
    page.Template = template_obj
    page.Scale = factor
    try:
        page.KeepUpdated = True
    except Exception:
        pass
    created = [page.Name, template_obj.Name]
    warnings = list(payload.get("warnings") or [])

    view_records: list[dict] = []
    for raw in views_payload:
        if not isinstance(raw, dict):
            _fail(INVALID_PARAMS, "views[] entries must be objects.")
        kind = str(raw.get("type") or "front")
        label = str(raw.get("label") or kind.title())
        view = doc.addObject(_VIEW_TYPE, _unique_name(doc, label))
        page.addView(view)
        view.Source = source_objects
        view.Direction = FreeCAD.Vector(*[float(item) for item in raw.get("direction") or (0, -1, 0)])
        view.XDirection = FreeCAD.Vector(*[float(item) for item in raw.get("x_direction") or (1, 0, 0)])
        view.X = float(raw.get("x") or 0.0)
        view.Y = float(raw.get("y") or 0.0)
        view.Scale = factor
        view.Label = label
        try:
            view.LockPosition = True
        except Exception:
            pass
        created.append(view.Name)
        record = {
            "name": view.Name,
            "label": view.Label,
            "type": kind,
            "scale": scale,
            "x": _num(view.X),
            "y": _num(view.Y),
            "direction": _vec(view.Direction),
            "x_direction": _vec(view.XDirection),
            "object": view,
        }
        view_records.append(record)
    doc.recompute()

    features = _source_features(source_objects)
    dimensioning, applied, uncovered, dim_warnings, dimension_detail = _apply_dimensions(
        doc,
        page,
        view_records,
        dimensions,
        payload.get("dimension_requests") or [],
        features,
        warnings,
    )
    for record in view_records:
        for dimension in record.get("dimensions", []):
            if dimension.get("name"):
                created.append(dimension["name"])
        try:
            record["edges"] = len(_visible_edges(record["object"], timeout=1.0))
        except Exception:
            record["edges"] = 0
        record.pop("object", None)
    doc.recompute()
    warnings = _dedupe(list(warnings) + dim_warnings)
    _write_page_meta(page, output, source_obj.Name, scale, dimensioning, applied)
    return {
        "ok": True,
        "document": _doc_info(doc),
        "page": {
            "name": page.Name,
            "label": page.Label,
            "type": page.TypeId,
            "template": template,
            "template_path": str(template_path),
            "scale": scale,
            "scale_factor": factor,
        },
        "views": view_records,
        "selected_scale": scale,
        "scale_source": str(payload.get("scale_source") or "auto"),
        "dimensioning": dimensioning,
        "dimensions_applied": applied,
        "dimensions_detail": dimension_detail,
        "features_uncovered": uncovered,
        "output": output,
        "warnings": warnings,
        "objects_created": created,
        "objects_modified": [],
    }

def _find_page(doc, name: str | None):
    if name:
        page = doc.getObject(str(name))
        if page is None:
            _fail(
                NOT_FOUND,
                f"Drawing page {name!r} was not found in document {doc.Name!r}.",
                suggestion="Call drawing_inspect to list pages.",
            )
        if page.TypeId != _PAGE_TYPE:
            _fail(
                CONFLICT,
                f"Object {name!r} is a {page.TypeId}, not a TechDraw page.",
                suggestion="Pass a page Name returned by drawing_create or drawing_inspect.",
            )
        return page
    for obj in doc.Objects:
        if obj.TypeId == _PAGE_TYPE:
            return obj
    _fail(
        NOT_FOUND,
        f"Document {doc.Name!r} has no TechDraw page.",
        suggestion="Call drawing_create first.",
    )


def _page_views(page) -> list[Any]:
    return [item for item in list(getattr(page, "Views", []) or []) if getattr(item, "TypeId", "") == _VIEW_TYPE]


def _page_dimensions(page) -> list[Any]:
    return [
        item
        for item in list(getattr(page, "Views", []) or [])
        if getattr(item, "TypeId", "") == _DIMENSION_TYPE
    ]


def _page_summary(page) -> dict[str, Any]:
    views = []
    for view in _page_views(page):
        try:
            edges = len(_visible_edges(view, timeout=1.0))
        except Exception:
            edges = 0
        views.append(
            {
                "name": view.Name,
                "label": view.Label,
                "scale": _num(getattr(view, "Scale", None)),
                "x": _num(getattr(view, "X", None)),
                "y": _num(getattr(view, "Y", None)),
                "direction": _vec(getattr(view, "Direction", None)),
                "x_direction": _vec(getattr(view, "XDirection", None)),
                "edges": edges,
                "state": list(getattr(view, "State", []) or []),
            }
        )
    dimensions = []
    for dimension in _page_dimensions(page):
        try:
            text = dimension.getText()
        except Exception:
            text = ""
        dimensions.append(
            {
                "name": dimension.Name,
                "label": dimension.Label,
                "text": text,
                "state": list(getattr(dimension, "State", []) or []),
            }
        )
    template_path = None
    try:
        template_path = page.Template.Template
    except Exception:
        pass
    output = _load_json(page, "MCPOutput", {})
    last_export = _load_json(page, "MCPLastExport", None)
    if last_export and last_export.get("path"):
        last_export["exists"] = Path(last_export["path"]).is_file()
    return {
        "name": page.Name,
        "label": page.Label,
        "type": page.TypeId,
        "template": getattr(page.Template, "Label", None) if getattr(page, "Template", None) else None,
        "template_path": template_path,
        "scale": getattr(page, "MCPScale", None) or _num(getattr(page, "Scale", None)),
        "scale_factor": _num(getattr(page, "Scale", None)),
        "source": getattr(page, "MCPSource", None),
        "dimensioning": getattr(page, "MCPDimensioning", None),
        "dimensions_applied": _load_json(page, "MCPDimensionsApplied", []),
        "output": output,
        "last_export": last_export,
        "views": views,
        "dimensions": dimensions,
    }

@method("drawing.export")
def drawing_export(ctx, params):
    doc = _document(params.get("document"))
    page = _find_page(doc, params.get("page"))
    fmt = str(params.get("format") or "").lower()
    if fmt not in _OUTPUT_FORMATS:
        _fail(
            INVALID_PARAMS,
            f"Unsupported drawing export format {fmt!r}.",
            suggestion="Use pdf, svg or dxf.",
            allowed=list(_OUTPUT_FORMATS),
        )
    raw_path = str(params.get("path") or "").strip()
    if not raw_path:
        _fail(INVALID_PARAMS, "drawing.export requires a target path.")
    path = Path(raw_path).expanduser()
    if path.suffix.lower().lstrip(".") != fmt:
        _fail(
            INVALID_PARAMS,
            f"Target path extension {path.suffix!r} does not match format {fmt!r}.",
            suggestion=f"Use a path ending in .{fmt}.",
        )
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except Exception as exc:
        _fail(OPERATION_FAILED, f"Could not create output directory: {exc}")
    overwrite = bool(params.get("overwrite", False))
    if path.exists():
        if not overwrite:
            _fail(
                CONFLICT,
                f"Output file already exists: {path}",
                suggestion="Pass overwrite=true or choose another path.",
                path=str(path),
            )
        try:
            path.unlink()
        except Exception as exc:
            _fail(OPERATION_FAILED, f"Could not replace existing file: {exc}")

    warnings: list[str] = []
    try:
        if fmt in ("pdf", "svg"):
            if not bool(FreeCAD.GuiUp):
                _fail(
                    GUI_REQUIRED,
                    f"{fmt.upper()} export requires the GUI backend in this FreeCAD build.",
                    suggestion="Start the GUI bridge for PDF/SVG, or export DXF headless.",
                    format=fmt,
                )
            try:
                import TechDrawGui  # type: ignore
            except Exception as exc:
                _fail(
                    GUI_REQUIRED,
                    f"TechDrawGui is not available ({exc}).",
                    suggestion="Start the GUI bridge for PDF/SVG export.",
                )
            if fmt == "pdf":
                TechDrawGui.exportPageAsPdf(page, str(path))
            else:
                TechDrawGui.exportPageAsSvg(page, str(path))
        else:
            TechDraw.writeDXFPage(page, str(path))
            if not any(_visible_edges(view, timeout=1.0) for view in _page_views(page)):
                warnings.append("VIEW_GEOMETRY_UNAVAILABLE")
    except ProtocolError:
        raise
    except Exception as exc:
        try:
            if path.exists():
                path.unlink()
        except Exception:
            pass
        _fail(
            OPERATION_FAILED,
            f"{fmt.upper()} export failed: {exc}",
            suggestion="Check the page/views and retry; use the GUI backend for PDF/SVG.",
        )
    if not path.is_file() or path.stat().st_size <= 0:
        _fail(
            OPERATION_FAILED,
            f"{fmt.upper()} exporter did not create a non-empty file.",
            suggestion="Check TechDraw page state and retry.",
            path=str(path),
        )
    size = path.stat().st_size
    try:
        if "MCPLastExport" not in list(getattr(page, "PropertiesList", []) or []):
            page.addProperty("App::PropertyString", "MCPLastExport", "MCP", "Last exported file (JSON)")
        page.MCPLastExport = json.dumps(
            {"format": fmt, "path": str(path), "bytes": size}, ensure_ascii=False
        )
    except Exception:
        pass
    return {
        "ok": True,
        "document": _doc_info(doc),
        "page": {"name": page.Name, "label": page.Label, "scale": _num(getattr(page, "Scale", None))},
        "format": fmt,
        "path": str(path),
        "bytes": size,
        "warnings": _dedupe(warnings),
        "objects_created": [],
        "objects_modified": [page.Name],
    }

@method("drawing.inspect")
def drawing_inspect(ctx, params):
    doc = _document(params.get("document"))
    name = params.get("page")
    if name:
        pages = [_find_page(doc, name)]
    else:
        pages = [obj for obj in doc.Objects if obj.TypeId == _PAGE_TYPE]
    summaries = [_page_summary(page) for page in pages]
    warnings: list[str] = []
    for summary in summaries:
        if not summary["views"]:
            warnings.append(f"DRAWING_HAS_NO_VIEWS:{summary['name']}")
    return {
        "ok": True,
        "document": _doc_info(doc),
        "pages": summaries,
        "warnings": _dedupe(warnings),
        "objects_created": [],
        "objects_modified": [],
    }

