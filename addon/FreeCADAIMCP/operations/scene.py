"""Scene inspection operations."""
from __future__ import annotations

from .helpers import document_summary, object_summary, selection_summary
from .registry import method


@method("scene.summary")
def summary(ctx, params):
    doc = ctx.active_document(params.get("document"))
    include_shape = bool(params.get("include_shape", False))
    return {
        "document": document_summary(doc),
        "objects": [object_summary(obj, include_shape=include_shape) for obj in doc.Objects],
        "selection": selection_summary(),
    }


@method("scene.object")
def object_info(ctx, params):
    doc = ctx.active_document(params.get("document"))
    obj = ctx.get_object(doc, params["name"])
    return object_summary(
        obj,
        include_shape=bool(params.get("include_shape", True)),
        include_properties=bool(params.get("include_properties", True)),
    )


@method("scene.selection")
def selection(ctx, params):
    return {"selection": selection_summary()}
