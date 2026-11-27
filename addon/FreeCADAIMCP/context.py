"""Per-request operation context: document lookup, objects and transactions."""
from __future__ import annotations

from typing import Any

from .protocol import CONFLICT, GUI_REQUIRED, NOT_FOUND, NO_DOCUMENT, ProtocolError
from .transactions import TransactionManager


class OperationContext:
    """Facade over the FreeCAD application used by operation handlers."""

    def __init__(self) -> None:
        self.transactions = TransactionManager()

    def active_document(self, name: str | None = None):
        import FreeCAD  # type: ignore

        if self.transactions.active:
            if name and name != self.transactions.doc_name:
                raise ProtocolError(
                    CONFLICT,
                    "An explicit transaction is active on another document",
                    {"transaction_document": self.transactions.doc_name, "requested": name},
                )
            doc = FreeCAD.getDocument(self.transactions.doc_name)
        elif name:
            doc = FreeCAD.getDocument(name)
        else:
            doc = FreeCAD.ActiveDocument
        if doc is None:
            raise ProtocolError(NO_DOCUMENT, "No active document. Create or open a document first.")
        return doc

    def document(self, name: str):
        import FreeCAD  # type: ignore

        doc = FreeCAD.getDocument(name)
        if doc is None:
            raise ProtocolError(NOT_FOUND, f"Document not found: {name}")
        return doc

    def get_object(self, doc, name: str):
        obj = doc.getObject(name) if doc is not None else None
        if obj is None:
            raise ProtocolError(NOT_FOUND, f"Object not found: {name}", {"document": getattr(doc, "Name", None)})
        return obj

    def gui(self):
        import FreeCAD  # type: ignore

        if not FreeCAD.GuiUp:
            raise ProtocolError(GUI_REQUIRED, "This operation requires the FreeCAD GUI")
        import FreeCADGui  # type: ignore

        return FreeCADGui
