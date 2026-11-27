"""Wire protocol shared by the FreeCAD bridge and the MCP server.

The wire format is newline-delimited JSON-RPC 2.0 over a localhost TCP
socket.  Keep this file in sync with ``src/freecad_ai_mcp/protocol.py``.
"""
from __future__ import annotations

import json
from typing import Any

PROTOCOL_VERSION = 1
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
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
GUI_REQUIRED = -32006
NO_DOCUMENT = -32007
PREVIEW_IN_TRANSACTION = -32008
TRANSACTION_ACTIVE = -32009
NO_TRANSACTION = -32010


class ProtocolError(Exception):
    """An error that can be returned to the MCP server as a JSON-RPC error."""

    def __init__(self, code: int, message: str, data: Any = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


def encode_message(payload: dict[str, Any]) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def decode_message(line: bytes | str) -> dict[str, Any]:
    if isinstance(line, bytes):
        line = line.decode("utf-8")
    obj = json.loads(line)
    if not isinstance(obj, dict):
        raise ProtocolError(PARSE_ERROR, "JSON-RPC message must be an object")
    return obj


def success(request_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def error(request_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": request_id, "error": err}
