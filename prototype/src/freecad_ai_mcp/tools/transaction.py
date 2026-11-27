"""Transaction and history tools."""
from __future__ import annotations

from .common import call


def register(mcp, bridge) -> None:
    @mcp.tool()
    def freecad_transaction_begin(label: str = "ai-operation", document: str | None = None) -> dict:
        """Begin an explicit transaction. Subsequent mutating tools join it until commit or rollback."""
        return call(bridge, "transaction.begin", label=label, document=document)

    @mcp.tool()
    def freecad_transaction_commit(document: str | None = None) -> dict:
        """Commit the active explicit transaction as one undo step."""
        return call(bridge, "transaction.commit", document=document)

    @mcp.tool()
    def freecad_transaction_rollback(document: str | None = None) -> dict:
        """Roll back the active explicit transaction."""
        return call(bridge, "transaction.rollback", document=document)

    @mcp.tool()
    def freecad_transaction_status(document: str | None = None) -> dict:
        """Return the active transaction state and the document undo stack names."""
        return call(bridge, "transaction.status", document=document)

    @mcp.tool()
    def freecad_undo(document: str | None = None) -> dict:
        """Undo the last FreeCAD transaction."""
        return call(bridge, "history.undo", document=document)

    @mcp.tool()
    def freecad_redo(document: str | None = None) -> dict:
        """Redo the last undone transaction."""
        return call(bridge, "history.redo", document=document)

    @mcp.tool()
    def freecad_history_info(document: str | None = None) -> dict:
        """Return undo mode, undo count and the undo stack names."""
        return call(bridge, "history.info", document=document)
