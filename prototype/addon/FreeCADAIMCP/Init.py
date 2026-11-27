"""FreeCAD non-GUI initialization for the AI MCP addon.

The bridge lives in the GUI process so it can operate the user's live
document.  This file intentionally stays empty; operation handlers are
imported lazily by ``server_manager`` when the bridge starts.
"""
