"""Localhost TCP bridge server for the FreeCAD AI operation layer."""
from __future__ import annotations

import os
import secrets
import socket
import threading
from datetime import datetime, timezone

import FreeCAD  # type: ignore

from . import __version__, state
from .client_session import ClientSession
from .protocol import DEFAULT_HOST, DEFAULT_PORT, PROTOCOL_VERSION


class BridgeServer:
    def __init__(self, dispatcher, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> None:
        self.dispatcher = dispatcher
        self.host = host
        self.port = port
        self.token = ""
        self._socket: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._running = False
        self._state_path = None

    @property
    def running(self) -> bool:
        return self._running

    @property
    def freecad_version(self) -> str:
        return ".".join(FreeCAD.Version()[:3])

    def start(self) -> "BridgeServer":
        if self._running:
            return self
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        actual_port = None
        for candidate in [self.port] + [self.port + i for i in range(1, 11)] + [0]:
            try:
                sock.bind((self.host, candidate))
                actual_port = sock.getsockname()[1]
                break
            except OSError:
                continue
        if actual_port is None:
            sock.close()
            raise RuntimeError(f"Could not bind the bridge on {self.host}")
        sock.listen(8)
        sock.settimeout(0.5)
        self._socket = sock
        self.port = actual_port
        self.token = secrets.token_urlsafe(32)
        self._running = True
        self._thread = threading.Thread(target=self._accept_loop, name="FreeCADAIMCP-Accept", daemon=True)
        self._thread.start()
        self._state_path = state.write_state(
            {
                "protocol": PROTOCOL_VERSION,
                "host": self.host,
                "port": self.port,
                "token": self.token,
                "pid": os.getpid(),
                "app": "FreeCAD",
                "version": self.freecad_version,
                "addon_version": __version__,
                "started_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        FreeCAD.Console.PrintMessage(f"FreeCAD AI MCP bridge listening on {self.host}:{self.port}\n")
        return self

    def stop(self) -> None:
        self._running = False
        if self._socket is not None:
            try:
                self._socket.close()
            except OSError:
                pass
            self._socket = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        try:
            self.dispatcher.stop()
        except Exception:
            pass
        state.remove_state()
        FreeCAD.Console.PrintMessage("FreeCAD AI MCP bridge stopped.\n")

    def info(self) -> dict:
        return {
            "host": self.host,
            "port": self.port,
            "running": self._running,
            "state_file": str(self._state_path) if self._state_path else None,
        }

    def _accept_loop(self) -> None:
        while self._running and self._socket is not None:
            try:
                conn, _addr = self._socket.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(
                target=ClientSession(conn, self).run,
                name="FreeCADAIMCP-Client",
                daemon=True,
            ).start()
