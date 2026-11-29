"""Dev-only GUI bridge used by the real-window recorder.

This is intentionally separate from the public MCP tool surface. It starts the
normal bridge and adds a tiny set of view commands so a reproducible recorder
can center the model and switch standard views while capturing the real
FreeCAD window.

Run with the GUI executable (not ``freecadcmd``)::

    D:\\freecad\\bin\\freecad.exe scripts\\dev\\gui_demo_bridge.py

The normal bridge methods are unchanged; ``demo.*`` is registered before the
dispatcher snapshots the handler table.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import FreeCAD  # type: ignore
import FreeCADGui  # type: ignore

ROOT = Path(__file__).resolve().parents[2]
BRIDGE_DIR = ROOT / "bridge"
if str(BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(BRIDGE_DIR))

from FreeCADMCPBridge.registry import method  # noqa: E402
from FreeCADMCPBridge.server_manager import start_server  # noqa: E402


def _active_view():
    gui_doc = FreeCADGui.ActiveDocument
    if gui_doc is None:
        raise RuntimeError("No active GUI document")
    view = gui_doc.activeView()
    if view is None:
        raise RuntimeError("The active document has no 3D view")
    return view


@method("demo.info")
def demo_info(ctx, params):
    gui_doc = FreeCADGui.ActiveDocument
    view = gui_doc.activeView() if gui_doc is not None else None
    return {
        "ok": True,
        "gui_up": bool(FreeCAD.GuiUp),
        "document": FreeCAD.ActiveDocument.Name if FreeCAD.ActiveDocument else None,
        "gui_document": gui_doc is not None,
        "active_view": view is not None,
    }


@method("demo.view")
def demo_view(ctx, params):
    """Switch to a standard view; the recorder calls demo.frame afterwards."""
    action = str(params.get("action") or "fit")
    view = _active_view()
    if action == "fit":
        try:
            view.fitAll()
        except Exception:
            pass
    elif action == "isometric":
        view.viewIsometric()
    elif action == "axonometric":
        view.viewAxonometric()
    elif action == "top":
        view.viewTop()
    elif action == "front":
        view.viewFront()
    elif action == "right":
        view.viewRight()
    else:
        raise ValueError(f"Unknown demo.view action: {action}")
    FreeCADGui.updateGui()
    return {"ok": True, "action": action, "document": FreeCAD.ActiveDocument.Name if FreeCAD.ActiveDocument else None}


@method("demo.frame")
def demo_frame(ctx, params):
    """Center the active model's bound box in the current view direction."""
    doc = FreeCAD.ActiveDocument
    if doc is None:
        raise RuntimeError("No active document")
    shape = None
    for obj in doc.Objects:
        if hasattr(obj, "Shape") and obj.Shape is not None and not obj.Shape.isNull():
            shape = obj.Shape
            break
    if shape is None:
        raise RuntimeError("No shape to frame")

    view = _active_view()
    center = shape.BoundBox.Center
    diagonal = max(shape.BoundBox.DiagonalLength, 34.0)
    direction = FreeCAD.Vector(view.getViewDirection())
    direction.normalize()
    distance = max(diagonal * 2.4, 120.0)
    height = max(diagonal * 1.8, 90.0)
    position = center - direction * distance
    camera = view.getCamera()
    camera = re.sub(
        r"(?m)^(\s*position\s+)[0-9.+-eE]+\s+[0-9.+-eE]+\s+[0-9.+-eE]+",
        rf"\g<1>{position.x:.6f} {position.y:.6f} {position.z:.6f}",
        camera,
    )
    camera = re.sub(r"(?m)^(\s*height\s+)[0-9.+-eE]+", rf"\g<1>{height:.6f}", camera)
    camera = re.sub(r"(?m)^(\s*focalDistance\s+)[0-9.+-eE]+", rf"\g<1>{distance:.6f}", camera)
    camera = re.sub(
        r"(?m)^(\s*nearDistance\s+)[0-9.+-eE]+",
        rf"\g<1>{max(distance - diagonal, 0.1):.6f}",
        camera,
    )
    camera = re.sub(
        r"(?m)^(\s*farDistance\s+)[0-9.+-eE]+",
        rf"\g<1>{distance + diagonal * 2.0:.6f}",
        camera,
    )
    view.setCamera(camera)
    FreeCADGui.updateGui()
    return {
        "ok": True,
        "center": list(center),
        "distance": distance,
        "height": height,
        "diagonal": diagonal,
    }


@method("demo.reset")
def demo_reset(ctx, params):
    """Close all documents so the recorder can start from a blank GUI."""
    names = list((FreeCAD.listDocuments() or {}).keys())
    for name in names:
        FreeCAD.closeDocument(name)
    FreeCADGui.updateGui()
    return {"ok": True, "closed": names}


@method("demo.hide_tasks")
def demo_hide_tasks(ctx, params):
    """Hide the Task/Combo dock so the recorder shows a clean 3D view."""
    try:
        from PySide2 import QtWidgets  # type: ignore
    except ImportError:
        from PySide6 import QtWidgets  # type: ignore

    main = FreeCADGui.getMainWindow()
    hidden = []
    for dock in main.findChildren(QtWidgets.QDockWidget):
        title = dock.windowTitle()
        if "task" in title.lower() or "任务" in title or "combo" in title.lower():
            dock.hide()
            hidden.append(title)
    FreeCADGui.updateGui()
    return {"ok": True, "hidden": hidden}


@method("demo.maximize")
def demo_maximize(ctx, params):
    """Maximize the active MDI subwindows (the main window stays maximized)."""
    try:
        from PySide2 import QtWidgets  # type: ignore
    except ImportError:
        from PySide6 import QtWidgets  # type: ignore

    main = FreeCADGui.getMainWindow()
    changed = []
    for window in main.findChildren(QtWidgets.QMdiSubWindow):
        if window.isVisible():
            window.showMaximized()
            changed.append(window.windowTitle())
    FreeCADGui.updateGui()
    return {"ok": True, "maximized": changed}


def main() -> None:
    server = start_server()
    print(f"FreeCAD demo GUI bridge on {server.host}:{server.port}; state file: {server.info()['state_file']}")
    print("Dev-only demo.view/demo.frame enabled. Keep FreeCAD open.")


main()
