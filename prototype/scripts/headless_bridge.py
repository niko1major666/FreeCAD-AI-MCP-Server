"""Run the FreeCAD AI MCP bridge without the GUI.

Usage:
    D:\\freecad\\bin\\freecadcmd.exe scripts\\headless_bridge.py

The process stays alive and serves the same authenticated JSON-RPC protocol
as the GUI addon. It is useful for automation and for testing the MCP server
without opening FreeCAD's main window.
"""
from __future__ import annotations

import queue
import sys
import threading
from pathlib import Path

sys.stdout.reconfigure(line_buffering=True)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "addon"))

import FreeCAD  # noqa: E402

from FreeCADAIMCP.bridge_server import BridgeServer  # noqa: E402
from FreeCADAIMCP.context import OperationContext  # noqa: E402
from FreeCADAIMCP.operations import get_handlers  # noqa: E402
from FreeCADAIMCP.protocol import (  # noqa: E402
    INTERNAL_ERROR,
    METHOD_NOT_FOUND,
    TIMEOUT,
    ProtocolError,
    error,
    success,
)


class HeadlessDispatcher:
    """Runs operations on the main thread, mirroring the GUI QTimer dispatcher."""

    def __init__(self) -> None:
        self._queue: queue.Queue = queue.Queue()
        self._context = OperationContext()
        self._handlers = get_handlers()
        self.running = True

    def stop(self) -> None:
        self.running = False

    def submit(self, request: dict, timeout: float | None = None) -> dict:
        event = threading.Event()
        box: dict = {}
        self._queue.put((request, box, event))
        if not event.wait(timeout or 60.0):
            return error(request.get("id"), TIMEOUT, "FreeCAD did not process the request in time")
        return box.get("response") or error(request.get("id"), INTERNAL_ERROR, "Empty response")

    def drain_forever(self) -> None:
        print("HEADLESS_DISPATCHER_READY", flush=True)
        while self.running:
            try:
                request, box, event = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                method = request.get("method")
                handler = self._handlers.get(method)
                if handler is None:
                    box["response"] = error(request.get("id"), METHOD_NOT_FOUND, f"Unknown method: {method}")
                else:
                    result = handler(self._context, request.get("params") or {})
                    box["response"] = success(request.get("id"), result)
            except ProtocolError as exc:
                box["response"] = error(request.get("id"), exc.code, exc.message, exc.data)
            except Exception as exc:  # pragma: no cover - defensive
                box["response"] = error(request.get("id"), INTERNAL_ERROR, f"{type(exc).__name__}: {exc}")
            finally:
                event.set()


dispatcher = HeadlessDispatcher()
server = BridgeServer(dispatcher)
server.start()
print(f"HEADLESS_BRIDGE {server.host}:{server.port}", flush=True)
print(f"STATE_FILE {server.info()['state_file']}", flush=True)
print(f"FREECAD {' '.join(FreeCAD.Version()[:3])}", flush=True)
try:
    dispatcher.drain_forever()
except KeyboardInterrupt:
    pass
finally:
    server.stop()
