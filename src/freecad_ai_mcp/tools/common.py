"""Shared MCP tool helpers: structured envelope and error mapping."""
from __future__ import annotations

from typing import Any

from mcp.shared.exceptions import MCPError

from ..bridge.protocol import (
    AUTH_FAILED,
    CONNECTION_FAILED,
    GUI_REQUIRED,
    NO_DOCUMENT,
    NOT_FOUND,
    TIMEOUT,
    BridgeError,
)


def _suggestion(code: int) -> str:
    if code == CONNECTION_FAILED:
        return "Start the bridge (freecadcmd bridge/headless_bridge.py) or the GUI workbench, then retry."
    if code == AUTH_FAILED:
        return "Restart the bridge so a fresh token/state file is written."
    if code == TIMEOUT:
        return "FreeCAD is busy; close modal dialogs or split the operation."
    if code == NO_DOCUMENT:
        return "Open or create a document, then retry."
    if code == NOT_FOUND:
        return "Call document_list first and use a returned Name."
    if code == GUI_REQUIRED:
        return "Use the GUI backend for this operation."
    return "Check the bridge log and retry."


def envelope(result: Any, next_actions: list[str] | None = None) -> dict:
    if not isinstance(result, dict):
        return {
            "ok": True,
            "objects_created": [],
            "objects_modified": [],
            "warnings": [],
            "next_actions": next_actions or [],
            "data": {"value": result},
        }
    data = {
        key: value
        for key, value in result.items()
        if key not in {"ok", "warnings", "next_actions", "objects_created", "objects_modified"}
    }
    return {
        "ok": bool(result.get("ok", True)),
        "objects_created": result.get("objects_created", []),
        "objects_modified": result.get("objects_modified", []),
        "warnings": result.get("warnings", []),
        "next_actions": result.get("next_actions", next_actions or []),
        "data": data,
    }


def call(bridge, method: str, *, next_actions: list[str] | None = None, **params: Any) -> dict:
    try:
        result = bridge.call(method, params)
    except BridgeError as exc:
        data = dict(exc.data or {})
        data.setdefault("retryable", exc.code in (CONNECTION_FAILED, TIMEOUT))
        data.setdefault("suggestion", _suggestion(exc.code))
        raise MCPError(exc.code, exc.message, data) from exc
    return envelope(result, next_actions)
