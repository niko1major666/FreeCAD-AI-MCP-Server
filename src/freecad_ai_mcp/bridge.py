"""TCP client for the FreeCAD bridge."""
from __future__ import annotations

import socket
import threading
from typing import Any

from .config import BridgeConfig
from .protocol import (
    MAX_LINE_BYTES,
    BridgeConnectionError,
    BridgeError,
    BridgeTimeoutError,
    decode_message,
    encode_message,
)


class FreeCADBridge:
    def __init__(self, config: BridgeConfig | None = None) -> None:
        self.config = config or BridgeConfig.load()
        self._socket: socket.socket | None = None
        self._reader = None
        self._lock = threading.Lock()
        self._next_id = 0
        self._connected = False

    @property
    def connected(self) -> bool:
        return self._connected

    def reload(self) -> None:
        with self._lock:
            self._close_locked()
            self.config = BridgeConfig.load()

    def close(self) -> None:
        with self._lock:
            self._close_locked()

    def status(self) -> dict[str, Any]:
        return {"connected": self._connected, **self.config.public()}

    def ping(self) -> dict[str, Any]:
        return self.call("system.ping")

    def call(self, method: str, params: dict[str, Any] | None = None) -> Any:
        with self._lock:
            try:
                return self._call_locked(method, params or {})
            except BridgeConnectionError:
                self._close_locked()
                self.config = BridgeConfig.load()
                return self._call_locked(method, params or {})
            except BridgeTimeoutError:
                self._close_locked()
                raise

    def _call_locked(self, method: str, params: dict[str, Any]) -> Any:
        self._ensure_connected()
        return self._request(method, params)

    def _ensure_connected(self) -> None:
        if self._socket is not None:
            return
        if not self.config.token:
            raise BridgeConnectionError(
                "No FreeCAD bridge token found. Start the AI MCP bridge in FreeCAD first.",
                {
                    "state_file": self.config.state_file,
                    "hint": "In FreeCAD open the AI MCP workbench and click Start AI MCP Bridge.",
                },
            )
        try:
            sock = socket.create_connection((self.config.host, self.config.port), timeout=self.config.timeout)
            sock.settimeout(self.config.timeout)
        except OSError as exc:
            raise BridgeConnectionError(
                f"Could not connect to FreeCAD at {self.config.host}:{self.config.port}: {exc}",
                {"state_file": self.config.state_file},
            ) from exc
        self._socket = sock
        self._reader = sock.makefile("rb")
        self._connected = True
        try:
            response = self._request("auth", {"token": self.config.token})
        except Exception:
            self._close_locked()
            raise
        if not isinstance(response, dict) or not response.get("auth"):
            self._close_locked()
            raise BridgeConnectionError("FreeCAD bridge rejected the token")

    def _request(self, method: str, params: dict[str, Any]) -> Any:
        self._next_id += 1
        request_id = self._next_id
        payload = {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}
        if self._socket is None or self._reader is None:
            raise BridgeConnectionError("Bridge is not connected")
        try:
            self._socket.sendall(encode_message(payload))
            line = self._reader.readline(MAX_LINE_BYTES + 1)
        except socket.timeout as exc:
            raise BridgeTimeoutError(f"FreeCAD did not answer {method} within {self.config.timeout}s") from exc
        except OSError as exc:
            raise BridgeConnectionError(f"Connection to FreeCAD failed: {exc}") from exc
        if not line:
            raise BridgeConnectionError("FreeCAD closed the bridge connection")
        if len(line) > MAX_LINE_BYTES:
            raise BridgeError(-32700, "Response too large")
        try:
            response = decode_message(line)
        except Exception as exc:
            raise BridgeError(-32700, f"Invalid response from FreeCAD: {exc}") from exc
        if response.get("id") != request_id:
            raise BridgeError(-32603, "Response id mismatch")
        if "error" in response:
            error = response["error"] or {}
            raise BridgeError(
                int(error.get("code", -32000)),
                str(error.get("message", "FreeCAD error")),
                error.get("data"),
            )
        return response.get("result")

    def _close_locked(self) -> None:
        try:
            if self._reader is not None:
                self._reader.close()
        except Exception:
            pass
        try:
            if self._socket is not None:
                self._socket.close()
        except Exception:
            pass
        self._reader = None
        self._socket = None
        self._connected = False
