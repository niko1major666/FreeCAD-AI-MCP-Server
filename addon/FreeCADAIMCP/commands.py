"""FreeCAD commands for the AI MCP workbench."""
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
            "MenuText": "Start AI MCP Bridge",
            "ToolTip": "Start the local bridge that lets MCP clients operate FreeCAD",
        }

    def IsActive(self):
        return True

    def Activated(self):
        try:
            server = start_server()
        except Exception as exc:
            FreeCAD.Console.PrintError(f"FreeCAD AI MCP start failed: {exc}\n")
            _message("AI MCP", f"Could not start the bridge:\n{exc}", "critical")
            return
        info = server.info()
        FreeCAD.Console.PrintMessage(f"FreeCAD AI MCP bridge: {info['host']}:{info['port']}\n")
        _message("AI MCP", f"Bridge listening on {info['host']}:{info['port']}\n\nState file:\n{info['state_file']}")


class StopCommand:
    def GetResources(self):
        return {
            "Pixmap": _icon("ai_mcp_stop.svg"),
            "MenuText": "Stop AI MCP Bridge",
            "ToolTip": "Stop the local AI MCP bridge",
        }

    def IsActive(self):
        return True

    def Activated(self):
        stop_server()
        FreeCAD.Console.PrintMessage("FreeCAD AI MCP bridge stopped.\n")


class StatusCommand:
    def GetResources(self):
        return {
            "Pixmap": _icon("ai_mcp_status.svg"),
            "MenuText": "AI MCP Status",
            "ToolTip": "Show the AI MCP bridge status",
        }

    def IsActive(self):
        return True

    def Activated(self):
        server = get_server()
        if server is None or not server.running:
            _message("AI MCP", "The AI MCP bridge is not running.")
            return
        info = server.info()
        _message(
            "AI MCP",
            f"Running on {info['host']}:{info['port']}\n\nState file:\n{info['state_file']}\n\n"
            "The MCP server reads this file automatically.",
        )


FreeCADGui.addCommand("AIMCP_Start", StartCommand())
FreeCADGui.addCommand("AIMCP_Stop", StopCommand())
FreeCADGui.addCommand("AIMCP_Status", StatusCommand())
