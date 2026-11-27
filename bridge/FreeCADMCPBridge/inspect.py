"""documents.inspect operation."""
from __future__ import annotations

import FreeCAD  # type: ignore

from .inspect_utils import build_tree, object_summary
from .protocol import NO_DOCUMENT, NOT_FOUND, ProtocolError
from .registry import method


def _document(name: str | None = None):
    if name:
        doc = FreeCAD.getDocument(name)
        if doc is None:
            raise ProtocolError(NOT_FOUND, f"Document not found: {name}")
        return doc
    doc = FreeCAD.ActiveDocument
    if doc is None:
        raise ProtocolError(NO_DOCUMENT, "No active document. Open or create a document first.")
    return doc


@method("documents.inspect")
def inspect_document(ctx, params):
    doc = _document(params.get("document"))
    include_shape = bool(params.get("include_shape", True))
    objects = [object_summary(obj, include_shape) for obj in doc.Objects]
    warnings = []
    for item in objects:
        shape = item.get("shape") or {}
        if include_shape and shape and not shape.get("valid", True):
            warnings.append(f"invalid_shape:{item['name']}")
    active = FreeCAD.ActiveDocument.Name if FreeCAD.ActiveDocument else None
    return {
        "ok": True,
        "document": {
            "name": doc.Name,
            "label": doc.Label,
            "file": doc.FileName,
            "active": doc.Name == active,
            "object_count": len(doc.Objects),
        },
        "objects": objects,
        "tree": build_tree(doc, objects),
        "warnings": warnings,
    }
