r"""Start the FreeCAD GUI MCP bridge without GUI automation.

Run this with ``freecad.exe`` (not freecadcmd)::

    D:\freecad\bin\freecad.exe scripts\gui_bridge.py

or use ``scripts\start_gui.ps1``. The GUI event loop keeps the bridge alive and
TechDrawGui becomes available, enabling PDF/SVG drawing export.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "bridge") not in sys.path:
    sys.path.insert(0, str(ROOT / "bridge"))

from FreeCADMCPBridge.server_manager import start_server  # noqa: E402


def main() -> None:
    server = start_server()
    print(f"FreeCAD MCP GUI bridge on {server.host}:{server.port}; state file: {server.info()['state_file']}")
    print("Keep FreeCAD open. Use scripts\\start_gui.ps1 for the standard launch path.")


main()
