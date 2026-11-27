"""FreeCAD workbench for the MCP bridge."""
from __future__ import annotations

import os

import FreeCAD  # type: ignore
import FreeCADGui  # type: ignore


class MCPWorkbench(FreeCADGui.Workbench):
    MenuText = "FreeCAD MCP"
    ToolTip = "FreeCAD MCP bridge (Phase 1: read-only)"
    Icon = os.path.join(os.path.dirname(__file__), "resources", "icons", "ai_mcp.svg")

    def Initialize(self):
        from . import commands  # noqa: F401

        toolbar = ["MCP_Start", "MCP_Stop", "MCP_Status"]
        self.appendToolbar("FreeCAD MCP", toolbar)
        self.appendMenu("FreeCAD MCP", toolbar)
        try:
            try:
                from PySide2 import QtCore  # type: ignore
            except ImportError:  # pragma: no cover - Qt6 builds
                from PySide6 import QtCore  # type: ignore

            QtCore.QTimer.singleShot(1000, self._maybe_autostart)
        except Exception:
            pass

    def _maybe_autostart(self) -> None:
        try:
            auto = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/FreeCADMCPBridge").GetBool("AutoStart", False)
            if not auto:
                return
            from .server_manager import start_server

            server = start_server()
            FreeCAD.Console.PrintMessage(f"FreeCAD MCP bridge auto-started on {server.host}:{server.port}\n")
        except Exception as exc:
            FreeCAD.Console.PrintError(f"FreeCAD MCP auto-start failed: {exc}\n")

    def Activated(self):
        pass

    def Deactivated(self):
        pass

    def GetClassName(self):
        return "Gui::PythonWorkbench"
