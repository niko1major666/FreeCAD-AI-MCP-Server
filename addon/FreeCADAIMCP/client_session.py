"""One authenticated client connection for the FreeCAD bridge."""
from __future__ import annotations

import hmac
import socket

from .protocol import (
    AUTH_FAILED,
    MAX_LINE_BYTES,
    PARSE_ERROR,
    PROTOCOL_VERSION,
    decode_message,
    encode_message,
    error,
    success,
)


class ClientSession:
    def __init__(self, conn: socket.socket, server) -> None:
        self.conn = conn
        self.server = server

    def run(self) -> None:
        conn = self.conn
        try:
            conn.settimeout(5.0)
            reader = conn.makefile("rb")
            writer = conn.makefile("wb")
            line = reader.readline(MAX_LINE_BYTES + 1)
            if not line:
                return
            if len(line) > MAX_LINE_BYTES:
                self._send(writer, error(None, PARSE_ERROR, "Request too large"))
                return
            try:
                request = decode_message(line)
            except Exception as exc:
                self._send(writer, error(None, PARSE_ERROR, str(exc)))
                return
            params = request.get("params") if isinstance(request.get("params"), dict) else {}
            token = str(params.get("token", ""))
            if request.get("method") != "auth" or not hmac.compare_digest(token, self.server.token):
                self._send(writer, error(request.get("id"), AUTH_FAILED, "Authentication failed"))
                return
            self._send(
                writer,
                success(
                    request.get("id"),
                    {
                        "auth": True,
                        "protocol": PROTOCOL_VERSION,
                        "app": "FreeCAD",
                        "version": self.server.freecad_version,
                    },
                ),
            )
            conn.settimeout(None)
            while self.server.running:
                line = reader.readline(MAX_LINE_BYTES + 1)
                if not line:
                    break
                if len(line) > MAX_LINE_BYTES:
                    self._send(writer, error(None, PARSE_ERROR, "Request too large"))
                    break
                try:
                    request = decode_message(line)
                except Exception as exc:
                    self._send(writer, error(None, PARSE_ERROR, str(exc)))
                    continue
                self._send(writer, self.server.dispatcher.submit(request))
        except (OSError, ValueError):
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass

    @staticmethod
    def _send(writer, payload: dict) -> None:
        writer.write(encode_message(payload))
        writer.flush()
