"""Bridge client tests against a fake TCP server."""
from __future__ import annotations

import json
import socket
import threading
import time

import pytest

from freecad_ai_mcp.bridge import FreeCADBridge
from freecad_ai_mcp.config import BridgeConfig
from freecad_ai_mcp.protocol import BridgeError, BridgeTimeoutError


class FakeServer:
    def __init__(self, token: str = "secret", delay: float = 0.0) -> None:
        self.token = token
        self.delay = delay
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("127.0.0.1", 0))
        self._sock.listen(5)
        self.port = self._sock.getsockname()[1]
        self._running = True
        self._thread = threading.Thread(target=self._accept_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        try:
            self._sock.close()
        except OSError:
            pass
        self._thread.join(timeout=2)

    def _accept_loop(self) -> None:
        while self._running:
            try:
                conn, _ = self._sock.accept()
            except OSError:
                return
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn: socket.socket) -> None:
        try:
            reader = conn.makefile("rb")
            writer = conn.makefile("wb")
            line = reader.readline()
            if not line:
                return
            request = json.loads(line)
            if request.get("method") != "auth" or (request.get("params") or {}).get("token") != self.token:
                self._send(writer, request, error={"code": -32005, "message": "Authentication failed"})
                return
            self._send(writer, request, result={"auth": True, "protocol": 1})
            while self._running:
                line = reader.readline()
                if not line:
                    break
                request = json.loads(line)
                if self.delay:
                    time.sleep(self.delay)
                method = request.get("method")
                if method == "system.ping":
                    self._send(writer, request, result={"app": "FreeCAD", "version": "1.0.0"})
                elif method == "scene.summary":
                    self._send(writer, request, result={"objects": [{"name": "Box"}]})
                elif method == "echo":
                    self._send(writer, request, result=request.get("params"))
                else:
                    self._send(writer, request, error={"code": -32601, "message": "Unknown method"})
        finally:
            try:
                conn.close()
            except OSError:
                pass

    @staticmethod
    def _send(writer, request, result=None, error=None) -> None:
        payload = {"jsonrpc": "2.0", "id": request.get("id")}
        if error is not None:
            payload["error"] = error
        else:
            payload["result"] = result
        writer.write((json.dumps(payload) + "\n").encode("utf-8"))
        writer.flush()


def config_for(server: FakeServer, token: str = "secret", timeout: float = 2.0) -> BridgeConfig:
    return BridgeConfig(host="127.0.0.1", port=server.port, token=token, timeout=timeout)


def test_roundtrip():
    server = FakeServer()
    try:
        bridge = FreeCADBridge(config_for(server))
        assert bridge.ping()["app"] == "FreeCAD"
        assert bridge.call("scene.summary")["objects"][0]["name"] == "Box"
        bridge.close()
    finally:
        server.stop()


def test_error_propagates():
    server = FakeServer()
    try:
        bridge = FreeCADBridge(config_for(server))
        with pytest.raises(BridgeError) as exc:
            bridge.call("nope")
        assert exc.value.code == -32601
        bridge.close()
    finally:
        server.stop()


def test_auth_failure():
    server = FakeServer()
    try:
        bridge = FreeCADBridge(config_for(server, token="wrong"))
        with pytest.raises(BridgeError) as exc:
            bridge.ping()
        assert exc.value.code == -32005
    finally:
        server.stop()


def test_timeout():
    server = FakeServer(delay=1.0)
    try:
        bridge = FreeCADBridge(config_for(server, timeout=0.2))
        with pytest.raises(BridgeTimeoutError):
            bridge.ping()
    finally:
        server.stop()
