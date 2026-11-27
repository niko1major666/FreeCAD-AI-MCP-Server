"""System-level operations: ping and capability discovery."""
from __future__ import annotations

import FreeCAD  # type: ignore

from ..protocol import PROTOCOL_VERSION
from .registry import method


@method("system.ping")
def ping(ctx, params):
    return {
        "app": "FreeCAD",
        "version": ".".join(FreeCAD.Version()[:3]),
        "gui": bool(FreeCAD.GuiUp),
        "protocol": PROTOCOL_VERSION,
    }


@method("system.methods")
def methods(ctx, params):
    from . import get_handlers

    return {"methods": sorted(get_handlers().keys())}
