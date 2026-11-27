"""Run the FreeCAD AI bridge with a real Qt event loop (no main window).

Usage:
    D:\\freecad\\bin\\freecadcmd.exe scripts\\qt_bridge.py

This exercises the same QTimer dispatcher used by the GUI addon, without
opening FreeCAD's main window.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.stdout.reconfigure(line_buffering=True)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "addon"))

from PySide2 import QtCore  # noqa: E402

app = QtCore.QCoreApplication(sys.argv)

from FreeCADAIMCP.bridge_server import BridgeServer  # noqa: E402
from FreeCADAIMCP.dispatcher import Dispatcher  # noqa: E402
from FreeCADAIMCP.operations import get_handlers  # noqa: E402

dispatcher = Dispatcher()
dispatcher.register_all(get_handlers())
dispatcher.start()

server = BridgeServer(dispatcher)
server.start()
print(f"QT_BRIDGE {server.host}:{server.port}", flush=True)
print(f"STATE_FILE {server.info()['state_file']}", flush=True)

# Auto-stop after 60 seconds so a test process never leaks.
QtCore.QTimer.singleShot(60000, app.quit)

try:
    app.exec_()
finally:
    server.stop()
