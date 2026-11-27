"""Shared helpers for MCP tool modules."""
from __future__ import annotations

from typing import Any

from mcp.shared.exceptions import MCPError

from ..protocol import BridgeError


def call(bridge, method: str, **params: Any) -> Any:
    try:
        return bridge.call(method, params)
    except BridgeError as exc:
        raise MCPError(exc.code, exc.message, exc.data) from exc


def placement_spec(
    position: list[float] | None = None,
    rotation_axis: list[float] | None = None,
    rotation_angle_deg: float = 0.0,
) -> dict[str, Any]:
    spec: dict[str, Any] = {}
    if position is not None:
        spec["position"] = position
    if rotation_axis is not None:
        spec["rotation"] = {"axis": rotation_axis, "angle_deg": rotation_angle_deg}
    return spec
