"""Document lifecycle operations."""
from __future__ import annotations

import os

import FreeCAD  # type: ignore

from ..protocol import CONFLICT, INVALID_PARAMS, NOT_FOUND, OPERATION_FAILED, ProtocolError
from .helpers import document_summary, ensure_can_write, require_confirm, require_path
from .registry import method


def _safe_name(name: str | None) -> str:
    cleaned = "".join(
        ch if (ch.isascii() and (ch.isalnum() or ch == "_")) else "_"
        for ch in (name or "")
    ).strip("_")
    return cleaned or "AI_Document"


@method("document.list")
def list_documents(ctx, params):
    active = FreeCAD.ActiveDocument.Name if FreeCAD.ActiveDocument else None
    documents = []
    for doc in FreeCAD.listDocuments().values():
        documents.append(
            {
                "name": doc.Name,
                "label": doc.Label,
                "file": doc.FileName,
                "active": doc.Name == active,
                "objects": len(doc.Objects),
            }
        )
    return {"documents": documents, "active": active}


@method("document.create")
def create(ctx, params):
    name = _safe_name(params.get("name"))
    try:
        doc = FreeCAD.newDocument(name)
    except Exception as exc:
        raise ProtocolError(CONFLICT, f"Could not create document '{name}': {exc}") from exc
    if params.get("label"):
        doc.Label = str(params["label"])
    FreeCAD.setActiveDocument(doc.Name)
    return document_summary(doc)


@method("document.open")
def open_document(ctx, params):
    path = require_path(params.get("path"))
    if not os.path.exists(path):
        raise ProtocolError(NOT_FOUND, f"File not found: {path}")
    try:
        doc = FreeCAD.openDocument(path)
    except Exception as exc:
        raise ProtocolError(OPERATION_FAILED, f"Could not open '{path}': {exc}") from exc
    FreeCAD.setActiveDocument(doc.Name)
    return document_summary(doc)


@method("document.save")
def save(ctx, params):
    doc = ctx.active_document(params.get("document"))
    path = params.get("path")
    if path:
        path = require_path(path)
        same_file = bool(doc.FileName) and os.path.normcase(os.path.abspath(doc.FileName)) == os.path.normcase(os.path.abspath(path))
        if not same_file:
            ensure_can_write(path, bool(params.get("overwrite", False)))
        try:
            doc.saveAs(path)
        except Exception as exc:
            raise ProtocolError(OPERATION_FAILED, f"Could not save '{path}': {exc}") from exc
    else:
        if not doc.FileName:
            raise ProtocolError(INVALID_PARAMS, "This document has no file path yet; pass an absolute path")
        try:
            doc.save()
        except Exception as exc:
            raise ProtocolError(OPERATION_FAILED, f"Could not save '{doc.FileName}': {exc}") from exc
    if not doc.FileName or not os.path.exists(doc.FileName):
        raise ProtocolError(OPERATION_FAILED, "FreeCAD did not report a saved file")
    return {"document": doc.Name, "path": doc.FileName, "saved": True, "size": os.path.getsize(doc.FileName)}


@method("document.close")
def close(ctx, params):
    require_confirm(params, "document.close")
    doc = ctx.active_document(params.get("document"))
    name = doc.Name
    if params.get("save"):
        if not doc.FileName:
            raise ProtocolError(INVALID_PARAMS, "Document has no path; save it with a path before closing")
        doc.save()
    FreeCAD.closeDocument(name)
    return {"closed": name}


@method("document.activate")
def activate(ctx, params):
    doc = ctx.document(params["name"])
    FreeCAD.setActiveDocument(doc.Name)
    return document_summary(doc)
