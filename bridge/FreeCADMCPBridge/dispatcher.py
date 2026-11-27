"""GUI dispatcher: socket threads enqueue, a QTimer drains on the GUI thread."""
from __future__ import annotations

import queue
import threading

from .executor import execute
from .operations import get_handlers
from .protocol import INTERNAL_ERROR, TIMEOUT, error
from .registry import OperationContext


class Dispatcher:
    backend = "gui"

    def __init__(self) -> None:
        self._queue: queue.Queue = queue.Queue()
        self._handlers = get_handlers()
        self._context = OperationContext(self.backend, self._queue.qsize)
        self._timer = None
        self._running = False

    @property
    def running(self) -> bool:
        return self._running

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

    def stop(self) -> None:
        self._running = False
        if self._timer is not None:
            self._timer.stop()
            self._timer = None

    def submit(self, request: dict, timeout: float | None = None) -> dict:
        if not self._running:
            return error(request.get("id"), INTERNAL_ERROR, "GUI dispatcher is not running")
        event = threading.Event()
        box: dict = {}
        self._queue.put((request, box, event))
        if not event.wait(timeout or 65.0):
            return error(request.get("id"), TIMEOUT, "FreeCAD did not process the request in time")
        return box.get("response") or error(request.get("id"), INTERNAL_ERROR, "Empty response")

    def _drain(self) -> None:
        for _ in range(8):
            try:
                request, box, event = self._queue.get_nowait()
            except queue.Empty:
                return
            try:
                box["response"] = execute(self._handlers, self._context, request)
            except Exception as exc:  # pragma: no cover - defensive
                box["response"] = error(request.get("id"), INTERNAL_ERROR, str(exc))
            finally:
                event.set()
