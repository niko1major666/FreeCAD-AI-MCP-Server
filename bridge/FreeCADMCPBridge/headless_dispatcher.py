"""Headless dispatcher: socket threads enqueue, the FreeCADCmd main thread executes."""
from __future__ import annotations

import queue
import threading

from .executor import execute
from .operations import get_handlers
from .protocol import INTERNAL_ERROR, TIMEOUT, error
from .registry import OperationContext


class HeadlessDispatcher:
    backend = "headless"

    def __init__(self) -> None:
        self._queue: queue.Queue = queue.Queue()
        self._handlers = get_handlers()
        self._context = OperationContext(self.backend, self._queue.qsize)
        self.running = True

    def stop(self) -> None:
        self.running = False

    def submit(self, request: dict, timeout: float | None = None) -> dict:
        event = threading.Event()
        box: dict = {}
        self._queue.put((request, box, event))
        if not event.wait(timeout or 65.0):
            return error(request.get("id"), TIMEOUT, "FreeCAD did not process the request in time")
        return box.get("response") or error(request.get("id"), INTERNAL_ERROR, "Empty response")

    def drain_forever(self) -> None:
        while self.running:
            try:
                request, box, event = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                box["response"] = execute(self._handlers, self._context, request)
            except Exception as exc:  # pragma: no cover - defensive
                box["response"] = error(request.get("id"), INTERNAL_ERROR, str(exc))
            finally:
                event.set()
