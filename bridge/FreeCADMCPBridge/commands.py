"""FreeCAD GUI commands for the MCP bridge."""
from __future__ import annotations

import os

import FreeCAD  # type: ignore
import FreeCADGui  # type: ignore

from .server_manager import get_server, start_server, stop_server

ICON_DIR = os.path.join(os.path.dirname(__file__), "resources", "icons")


def _icon(name: str) -> str:
    return os.path.join(ICON_DIR, name)


def _message(title: str, text: str, kind: str = "information") -> None:
    try:
        from PySide2 import QtWidgets  # type: ignore
    except ImportError:  # pragma: no cover
        from PySide6 import QtWidgets  # type: ignore
    getattr(QtWidgets.QMessageBox, kind)(FreeCADGui.getMainWindow(), title, text)


class StartCommand:
    def GetResources(self):
        return {
            "Pixmap": _icon("ai_mcp_start.svg"),
            "MenuText": "Start MCP Bridge",
            "ToolTip": "Start the local FreeCAD MCP bridge (GUI backend)",
        }

    def IsActive(self):
        return True

    def Activated(self):
        try:
            server = start_server()
        except Exception as exc:
            FreeCAD.Console.PrintError(f"FreeCAD MCP start failed: {exc}\n")
            _message("FreeCAD MCP", f"Could not start the bridge:\n{exc}", "critical")
            return
        info = server.info()
        _message(
            "FreeCAD MCP",
            f"Bridge running on {info['host']}:{info['port']}\n\nState file:\n{info['state_file']}",
        )


class StopCommand:
    def GetResources(self):
        return {
            "Pixmap": _icon("ai_mcp_stop.svg"),
            "MenuText": "Stop MCP Bridge",
            "ToolTip": "Stop the local FreeCAD MCP bridge",
        }

    def IsActive(self):
        return True

    def Activated(self):
        stop_server()
        FreeCAD.Console.PrintMessage("FreeCAD MCP bridge stopped.\n")


class StatusCommand:
    def GetResources(self):
        return {
            "Pixmap": _icon("ai_mcp_status.svg"),
            "MenuText": "MCP Bridge Status",
            "ToolTip": "Show the FreeCAD MCP bridge status",
        }

    def IsActive(self):
        return True

    def Activated(self):
        server = get_server()
        if server is None or not server.running:
            _message("FreeCAD MCP", "The MCP bridge is not running.")
            return
        info = server.info()
        _message(
            "FreeCAD MCP",
            f"Backend: {info['backend']}\nListening: {info['host']}:{info['port']}\n\nState file:\n{info['state_file']}",
        )


FreeCADGui.addCommand("MCP_Start", StartCommand())
FreeCADGui.addCommand("MCP_Stop", StopCommand())
FreeCADGui.addCommand("MCP_Status", StatusCommand())
