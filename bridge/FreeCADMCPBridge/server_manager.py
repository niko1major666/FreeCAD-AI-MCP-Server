"""Singleton lifecycle for the GUI bridge."""
from __future__ import annotations

from .bridge_server import BridgeServer
from .dispatcher import Dispatcher

_server: BridgeServer | None = None


def start_server() -> BridgeServer:
    global _server
    if _server is not None and _server.running:
        return _server
    dispatcher = Dispatcher()
    dispatcher.start()
    server = BridgeServer(dispatcher)
    try:
        server.start()
    except Exception:
        dispatcher.stop()
        raise
    _server = server
    return server


def stop_server() -> None:
    global _server
    if _server is None:
        return
    try:
        _server.stop()
    finally:
        _server = None


def get_server() -> BridgeServer | None:
    return _server


def is_running() -> bool:
    return _server is not None and _server.running
