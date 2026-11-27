"""Focused probe: explicit transaction + object naming through the addon."""
import sys
import traceback
from pathlib import Path

sys.stdout.reconfigure(line_buffering=True)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "addon"))

import FreeCAD  # noqa: E402

from FreeCADAIMCP.context import OperationContext  # noqa: E402
from FreeCADAIMCP.operations import get_handlers  # noqa: E402

handlers = get_handlers()
ctx = OperationContext()

print("create", handlers["document.create"](ctx, {"name": "TxProbe"}))
doc = FreeCAD.getDocument("TxProbe")
print("active", FreeCAD.ActiveDocument.Name if FreeCAD.ActiveDocument else None)
print("begin", handlers["transaction.begin"](ctx, {"label": "probe"}))
print("state", ctx.transactions.active, doc.HasPendingTransaction, doc.UndoMode)

result = handlers["primitive.create"](ctx, {"kind": "torus", "radius": 8, "radius2": 2, "name": "TorusTemp"})
print("torus name", result.get("name"))
print("objects", [obj.Name for obj in doc.Objects])
print("lookup", doc.getObject("TorusTemp"))

try:
    print("rollback", handlers["transaction.rollback"](ctx, {}))
except Exception:
    traceback.print_exc()

print("objects after rollback", [obj.Name for obj in doc.Objects])

print("--- commit path ---")
print("begin2", handlers["transaction.begin"](ctx, {"label": "probe2"}))
handlers["primitive.create"](ctx, {"kind": "sphere", "radius": 2, "name": "SphereKeep"})
print("objects", [obj.Name for obj in doc.Objects])
print("commit", handlers["transaction.commit"](ctx, {}))
print("objects after commit", [obj.Name for obj in doc.Objects])
print("undo", handlers["history.undo"](ctx, {}))
print("objects after undo", [obj.Name for obj in doc.Objects])
print("done")
