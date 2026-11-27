"""Shared request executor for headless and GUI dispatchers."""
from __future__ import annotations

import traceback

import FreeCAD  # type: ignore

from .protocol import (
    INTERNAL_ERROR,
    INVALID_REQUEST,
    METHOD_NOT_FOUND,
    ProtocolError,
    error,
    success,
)


def execute(handlers, context, request: dict) -> dict:
    request_id = request.get("id")
    if request.get("jsonrpc") != "2.0" or not isinstance(request.get("method"), str):
        return error(request_id, INVALID_REQUEST, "Invalid JSON-RPC request")
    method = request["method"]
    params = request.get("params") or {}
    if not isinstance(params, dict):
        return error(request_id, INVALID_REQUEST, "params must be an object")
    handler = handlers.get(method)
    if handler is None:
        return error(request_id, METHOD_NOT_FOUND, f"Unknown method: {method}")
    try:
        return success(request_id, handler(context, params))
    except ProtocolError as exc:
        return error(request_id, exc.code, exc.message, exc.data)
    except Exception as exc:
        FreeCAD.Console.PrintError("FreeCAD MCP bridge operation failed:\n" + traceback.format_exc() + "\n")
        return error(request_id, INTERNAL_ERROR, f"{type(exc).__name__}: {exc}")
