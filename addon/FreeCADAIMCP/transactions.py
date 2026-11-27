"""Transaction management for the AI operation layer.

FreeCAD 1.x transactions are *not* nestable: ``Document.openTransaction(name)``
sets the active transaction name and a transaction is created lazily on the
first change.  We therefore support one explicit transaction at a time, plus
an implicit auto-commit transaction for single operations and an implicit
rollback transaction for previews (``dry_run``).
"""
from __future__ import annotations

from typing import Any, Callable

from .protocol import CONFLICT, NO_TRANSACTION, PREVIEW_IN_TRANSACTION, ProtocolError


class TransactionManager:
    def __init__(self) -> None:
        self._active = False
        self._label = ""
        self._doc_name = ""

    @property
    def active(self) -> bool:
        return self._active

    @property
    def label(self) -> str:
        return self._label

    @property
    def doc_name(self) -> str:
        return self._doc_name

    @staticmethod
    def _ensure_undo(doc) -> None:
        try:
            if int(getattr(doc, "UndoMode", 1)) == 0:
                doc.UndoMode = 1
        except Exception:
            pass

    def run(
        self,
        doc,
        label: str,
        fn: Callable[[], Any],
        dry_run: bool = False,
    ) -> tuple[Any, dict[str, Any]]:
        """Run ``fn`` inside a transaction and return ``(result, metadata)``."""
        self._ensure_undo(doc)

        if dry_run:
            if self._active:
                raise ProtocolError(
                    PREVIEW_IN_TRANSACTION,
                    "Cannot run a preview inside an explicit transaction. Commit or roll it back first.",
                    {"label": self._label, "document": self._doc_name},
                )
            doc.openTransaction("AI preview: " + label)
            try:
                result = fn()
            finally:
                try:
                    doc.abortTransaction()
                    doc.recompute()
                except Exception:
                    pass
            return result, {"mode": "preview", "label": label, "committed": False, "rolled_back": True}

        if self._active:
            if doc.Name != self._doc_name:
                raise ProtocolError(
                    CONFLICT,
                    "An explicit transaction is active on another document",
                    {"transaction_document": self._doc_name, "requested": doc.Name},
                )
            result = fn()
            return result, {"mode": "explicit", "label": self._label, "committed": False}

        doc.openTransaction("AI: " + label)
        try:
            result = fn()
            doc.recompute()
            doc.commitTransaction()
            doc.recompute()
        except Exception:
            try:
                doc.abortTransaction()
                doc.recompute()
            except Exception:
                pass
            raise
        return result, {"mode": "auto", "label": label, "committed": True}

    def begin(self, doc, label: str) -> dict[str, Any]:
        if self._active:
            raise ProtocolError(
                CONFLICT,
                "A transaction is already active",
                {"label": self._label, "document": self._doc_name},
            )
        self._ensure_undo(doc)
        doc.openTransaction("AI: " + label)
        self._active = True
        self._label = label
        self._doc_name = doc.Name
        return self.status(doc)

    def commit(self, doc) -> dict[str, Any]:
        self._require_active(doc)
        label = self._label
        doc.commitTransaction()
        doc.recompute()
        self._clear()
        return {"committed": True, "label": label, "document": doc.Name}

    def abort(self, doc) -> dict[str, Any]:
        self._require_active(doc)
        label = self._label
        doc.abortTransaction()
        doc.recompute()
        self._clear()
        return {"rolled_back": True, "label": label, "document": doc.Name}

    def status(self, doc=None) -> dict[str, Any]:
        return {
            "active": self._active,
            "label": self._label,
            "document": self._doc_name,
            "has_pending_transaction": bool(getattr(doc, "HasPendingTransaction", False)) if doc is not None else None,
            "undo_names": list(getattr(doc, "UndoNames", [])) if doc is not None else None,
        }

    def _require_active(self, doc) -> None:
        if not self._active:
            raise ProtocolError(NO_TRANSACTION, "No explicit transaction is active")
        if doc.Name != self._doc_name:
            raise ProtocolError(
                CONFLICT,
                "The active transaction belongs to another document",
                {"transaction_document": self._doc_name, "requested": doc.Name},
            )

    def _clear(self) -> None:
        self._active = False
        self._label = ""
        self._doc_name = ""
