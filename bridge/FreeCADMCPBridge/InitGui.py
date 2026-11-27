"""FreeCAD GUI initialization for the MCP bridge addon."""
from __future__ import annotations

import os
import sys

import FreeCAD  # type: ignore
import FreeCADGui  # type: ignore

try:
    _ADDON_DIR = os.path.dirname(os.path.abspath(__file__))
except NameError:  # pragma: no cover - FreeCAD executes this as a script
    _ADDON_DIR = os.path.join(FreeCAD.getUserAppDataDir(), "Mod", "FreeCADMCPBridge")
_MOD_DIR = os.path.dirname(_ADDON_DIR)
if _MOD_DIR not in sys.path:
    sys.path.insert(0, _MOD_DIR)

try:
    from FreeCADMCPBridge import workbench

    FreeCADGui.addWorkbench(workbench.MCPWorkbench())
except Exception:
    import traceback

    FreeCAD.Console.PrintError("FreeCAD MCP bridge: failed to load workbench:\n" + traceback.format_exc() + "\n")
