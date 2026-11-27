"""Explicit transaction and undo/redo operations."""
from __future__ import annotations

from .helpers import document_summary
from .registry import method


@method("transaction.begin")
def begin(ctx, params):
    doc = ctx.active_document(params.get("document"))
    return ctx.transactions.begin(doc, str(params.get("label", "ai-operation")))


@method("transaction.commit")
def commit(ctx, params):
    doc = ctx.active_document(params.get("document"))
    return ctx.transactions.commit(doc)


@method("transaction.rollback")
def rollback(ctx, params):
    doc = ctx.active_document(params.get("document"))
    return ctx.transactions.abort(doc)


@method("transaction.status")
def status(ctx, params):
    doc = ctx.active_document(params.get("document"))
    return ctx.transactions.status(doc)


def _ensure_undo(doc) -> None:
    try:
        if int(getattr(doc, "UndoMode", 1)) == 0:
            doc.UndoMode = 1
    except Exception:
        pass


@method("history.undo")
def undo(ctx, params):
    doc = ctx.active_document(params.get("document"))
    _ensure_undo(doc)
    doc.undo()
    doc.recompute()
    return document_summary(doc)


@method("history.redo")
def redo(ctx, params):
    doc = ctx.active_document(params.get("document"))
    _ensure_undo(doc)
    doc.redo()
    doc.recompute()
    return document_summary(doc)


@method("history.info")
def info(ctx, params):
    doc = ctx.active_document(params.get("document"))
    return {
        "document": doc.Name,
        "undo_mode": int(getattr(doc, "UndoMode", 0)),
        "undo_count": int(getattr(doc, "UndoCount", 0)),
        "undo_names": list(getattr(doc, "UndoNames", [])),
        "has_pending_transaction": bool(getattr(doc, "HasPendingTransaction", False)),
    }
