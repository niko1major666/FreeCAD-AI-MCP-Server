"""Phase 1 read-only operations: ping, status, documents.list."""
from __future__ import annotations

import os

import FreeCAD  # type: ignore

from .protocol import PROTOCOL_VERSION
from .registry import HANDLERS, method


def assembly_available() -> bool:
    try:
        import Assembly  # noqa: F401

        return True
    except Exception:
        return False


def freecad_version() -> str:
    return ".".join(FreeCAD.Version()[:3])


@method("bridge.ping")
def ping(ctx, params):
    return {
        "ok": True,
        "backend": ctx.backend,
        "freecad_version": freecad_version(),
        "gui": bool(FreeCAD.GuiUp),
        "assembly_available": assembly_available(),
        "protocol": PROTOCOL_VERSION,
    }


@method("bridge.status")
def status(ctx, params):
    active = FreeCAD.ActiveDocument.Name if FreeCAD.ActiveDocument else None
    documents = FreeCAD.listDocuments() or {}
    return {
        "ok": True,
        "backend": ctx.backend,
        "pid": os.getpid(),
        "documents": len(documents),
        "active_document": active,
        "queue_depth": ctx.queue_depth(),
        "freecad_version": freecad_version(),
        "gui": bool(FreeCAD.GuiUp),
        "assembly_available": assembly_available(),
    }


@method("documents.list")
def list_documents(ctx, params):
    active = FreeCAD.ActiveDocument.Name if FreeCAD.ActiveDocument else None
    documents = []
    for doc in (FreeCAD.listDocuments() or {}).values():
        documents.append(
            {
                "name": doc.Name,
                "label": doc.Label,
                "file": doc.FileName,
                "active": doc.Name == active,
                "objects_count": len(doc.Objects),
            }
        )
    return {"ok": True, "documents": documents, "active": active}


# Ensure documents.inspect is registered.
from . import inspect as _inspect  # noqa: E402,F401

# Ensure model.create / model.inspect / model.list are registered.
from . import model as _model  # noqa: E402,F401

# Ensure assembly.geometry / assembly.create / assembly.add_joint / assembly.solve /
# assembly.inspect / assembly.list are registered (Phase 3B, placement backend only).
from . import assembly as _assembly  # noqa: E402,F401

# Ensure drawing.geometry / drawing.create / drawing.export / drawing.inspect are registered.
from . import drawing as _drawing  # noqa: E402,F401


def get_handlers():
    return dict(HANDLERS)
