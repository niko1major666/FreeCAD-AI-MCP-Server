"""Wire protocol for the FreeCAD bridge client.

Keep in sync with ``bridge/FreeCADMCPBridge/protocol.py``.
"""
from __future__ import annotations

import json
from typing import Any

PROTOCOL_VERSION = 1
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8766
DEFAULT_TIMEOUT = 60.0
MAX_LINE_BYTES = 4 * 1024 * 1024

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603

OPERATION_FAILED = -32000
NOT_FOUND = -32001
CONFLICT = -32002
UNSUPPORTED = -32003
TIMEOUT = -32004
AUTH_FAILED = -32005
NO_DOCUMENT = -32006
GUI_REQUIRED = -32007
CONNECTION_FAILED = -32099


class BridgeError(RuntimeError):
    def __init__(self, code: int, message: str, data: Any = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


class BridgeConnectionError(BridgeError):
    def __init__(self, message: str, data: Any = None):
        super().__init__(CONNECTION_FAILED, message, data)


class BridgeTimeoutError(BridgeError):
    def __init__(self, message: str, data: Any = None):
        super().__init__(TIMEOUT, message, data)


def encode_message(payload: dict[str, Any]) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def decode_message(line: bytes | str) -> dict[str, Any]:
    if isinstance(line, bytes):
        line = line.decode("utf-8")
    obj = json.loads(line)
    if not isinstance(obj, dict):
        raise BridgeError(PARSE_ERROR, "JSON-RPC message must be an object")
    return obj
