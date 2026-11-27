"""Main-thread dispatcher for bridge requests.

FreeCAD's document API must be touched from the GUI thread, so the socket
threads only enqueue requests; a QTimer drains the queue on the main thread.
"""
from __future__ import annotations

import queue
import threading
import traceback

import FreeCAD  # type: ignore

from .context import OperationContext
from .protocol import (
    INTERNAL_ERROR,
    INVALID_REQUEST,
    METHOD_NOT_FOUND,
    TIMEOUT,
    ProtocolError,
    error,
    success,
)


class Dispatcher:
    def __init__(self, timeout: float = 65.0) -> None:
        self._queue: queue.Queue = queue.Queue()
        self._handlers: dict = {}
        self._context = OperationContext()
        self._timer = None
        self._running = False
        self.timeout = timeout

    @property
    def running(self) -> bool:
        return self._running

    def register_all(self, handlers: dict) -> None:
        self._handlers.update(handlers)

    def start(self) -> None:
        if self._running:
            return
        try:
            from PySide2 import QtCore  # type: ignore
        except ImportError:  # pragma: no cover - Qt6 builds
            from PySide6 import QtCore  # type: ignore

        self._timer = QtCore.QTimer()
        self._timer.timeout.connect(self._drain)
        self._timer.start(10)
        self._running = True
        FreeCAD.Console.PrintMessage(f"FreeCAD AI MCP dispatcher started ({len(self._handlers)} operations).\n")

    def stop(self) -> None:
        self._running = False
        if self._timer is not None:
            self._timer.stop()
            self._timer = None

    def submit(self, request: dict, timeout: float | None = None) -> dict:
        if not self._running:
            return error(request.get("id"), INTERNAL_ERROR, "Dispatcher is not running")
        event = threading.Event()
        box: dict = {}
        self._queue.put((request, box, event))
        if not event.wait(timeout or self.timeout):
            return error(request.get("id"), TIMEOUT, "FreeCAD did not process the request in time")
        return box.get("response") or error(request.get("id"), INTERNAL_ERROR, "Empty response")

    def _drain(self) -> None:
        for _ in range(8):
            try:
                request, box, event = self._queue.get_nowait()
            except queue.Empty:
                return
            try:
                box["response"] = self._execute(request)
            except Exception as exc:  # pragma: no cover - defensive
                box["response"] = error(request.get("id"), INTERNAL_ERROR, str(exc))
            finally:
                event.set()

    def _execute(self, request: dict) -> dict:
        request_id = request.get("id")
        if request.get("jsonrpc") != "2.0" or not isinstance(request.get("method"), str):
            return error(request_id, INVALID_REQUEST, "Invalid JSON-RPC request")
        method = request["method"]
        params = request.get("params") or {}
        if not isinstance(params, dict):
            return error(request_id, INVALID_REQUEST, "params must be an object")
        handler = self._handlers.get(method)
        if handler is None:
            return error(request_id, METHOD_NOT_FOUND, f"Unknown method: {method}")
        try:
            return success(request_id, handler(self._context, params))
        except ProtocolError as exc:
            return error(request_id, exc.code, exc.message, exc.data)
        except Exception as exc:
            FreeCAD.Console.PrintError("FreeCAD AI MCP operation failed:\n" + traceback.format_exc() + "\n")
            return error(request_id, INTERNAL_ERROR, f"{type(exc).__name__}: {exc}")
