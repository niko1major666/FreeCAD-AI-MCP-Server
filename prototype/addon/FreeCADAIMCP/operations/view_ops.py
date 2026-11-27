"""GUI view operations (fit, camera presets, screenshots)."""
from __future__ import annotations

import os

from ..protocol import GUI_REQUIRED, INVALID_PARAMS, OPERATION_FAILED, ProtocolError
from .helpers import ensure_parent, require_path
from .registry import method


def _view(ctx):
    gui = ctx.gui()
    doc = gui.ActiveDocument
    if doc is None or doc.ActiveView is None:
        raise ProtocolError(GUI_REQUIRED, "No active 3D view")
    return gui, doc.ActiveView


@method("view.fit")
def fit(ctx, params):
    gui, view = _view(ctx)
    view.fitAll()
    gui.updateGui()
    return {"fitted": True}


@method("view.isometric")
def isometric(ctx, params):
    gui, view = _view(ctx)
    view.viewIsometric()
    gui.updateGui()
    return {"view": "isometric"}


@method("view.set_view")
def set_view(ctx, params):
    gui, view = _view(ctx)
    name = str(params.get("view", "isometric")).lower()
    mapping = {
        "top": view.viewTop,
        "bottom": view.viewBottom,
        "front": view.viewFront,
        "rear": view.viewRear,
        "left": view.viewLeft,
        "right": view.viewRight,
        "isometric": view.viewIsometric,
        "axonometric": view.viewAxonometric,
    }
    action = mapping.get(name)
    if action is None:
        raise ProtocolError(INVALID_PARAMS, f"Unknown view: {name}", {"allowed": sorted(mapping)})
    action()
    gui.updateGui()
    return {"view": name}


@method("view.screenshot")
def screenshot(ctx, params):
    gui, view = _view(ctx)
    path = require_path(params.get("path"), {".png"})
    ensure_parent(path)
    width = int(params.get("width", 1280))
    height = int(params.get("height", 720))
    if width <= 0 or height <= 0:
        raise ProtocolError(INVALID_PARAMS, "width and height must be positive")
    try:
        view.saveImage(path, width, height, "White")
    except Exception as exc:
        raise ProtocolError(OPERATION_FAILED, f"Screenshot failed: {exc}") from exc
    if not os.path.exists(path):
        raise ProtocolError(OPERATION_FAILED, "Screenshot was not created", {"path": path})
    return {"path": path, "size": os.path.getsize(path), "width": width, "height": height}
