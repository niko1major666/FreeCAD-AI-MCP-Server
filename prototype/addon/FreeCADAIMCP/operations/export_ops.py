"""Import and export operations."""
from __future__ import annotations

import os

import Import  # type: ignore
import Mesh  # type: ignore

from ..protocol import INVALID_PARAMS, NOT_FOUND, OPERATION_FAILED, ProtocolError
from .helpers import ensure_can_write, ensure_parent, mutating, require_path
from .registry import method

EXPORT_EXTENSIONS = {".step", ".stp", ".iges", ".igs", ".brep", ".stl", ".obj", ".fcstd"}
IMPORT_EXTENSIONS = {".step", ".stp", ".iges", ".igs", ".brep", ".stl", ".obj"}
MESH_EXTENSIONS = {".stl", ".obj"}


def _selected_objects(ctx, doc, names):
    if not names:
        objects = []
        for obj in doc.Objects:
            shape = getattr(obj, "Shape", None)
            try:
                if shape is not None and not shape.isNull():
                    objects.append(obj)
            except Exception:
                continue
        if not objects:
            raise ProtocolError(INVALID_PARAMS, "No shape objects to export")
        return objects
    if not isinstance(names, list):
        raise ProtocolError(INVALID_PARAMS, "objects must be a list of object names")
    return [ctx.get_object(doc, name) for name in names]


@method("export.file")
def export_file(ctx, params):
    doc = ctx.active_document(params.get("document"))
    path = require_path(params.get("path"), EXPORT_EXTENSIONS)
    ensure_parent(path)
    ensure_can_write(path, bool(params.get("overwrite", False)))
    extension = os.path.splitext(path)[1].lower()
    objects = _selected_objects(ctx, doc, params.get("objects"))
    try:
        if extension == ".fcstd":
            doc.saveAs(path)
        elif extension in MESH_EXTENSIONS:
            Mesh.export(objects, path)
        else:
            Import.export(objects, path)
    except Exception as exc:
        raise ProtocolError(OPERATION_FAILED, f"Export failed: {exc}") from exc
    if not os.path.exists(path):
        raise ProtocolError(OPERATION_FAILED, "Exporter did not create a file", {"path": path})
    return {
        "path": path,
        "format": extension.lstrip("."),
        "size": os.path.getsize(path),
        "objects": [obj.Name for obj in objects],
    }


@method("import.file")
@mutating()
def import_file(ctx, params):
    doc = ctx.active_document(params.get("document"))
    path = require_path(params.get("path"), IMPORT_EXTENSIONS)
    if not os.path.exists(path):
        raise ProtocolError(NOT_FOUND, f"File not found: {path}")
    before = {obj.Name for obj in doc.Objects}
    extension = os.path.splitext(path)[1].lower()
    try:
        if extension in MESH_EXTENSIONS:
            Mesh.insert(path, doc.Name)
        else:
            Import.insert(path, doc.Name)
    except Exception as exc:
        raise ProtocolError(OPERATION_FAILED, f"Import failed: {exc}") from exc
    doc.recompute()
    imported = [obj.Name for obj in doc.Objects if obj.Name not in before]
    return {"path": path, "format": extension.lstrip("."), "imported": imported}
