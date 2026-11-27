"""End-to-end smoke test for the FreeCAD addon.

Run with the bundled FreeCAD Python:

    D:\\freecad\\bin\\freecadcmd.exe tests\\freecad_smoke.py

It exercises the operation handlers directly (no socket/GUI), which is the
fastest way to validate the FreeCAD API surface used by the bridge.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.stdout.reconfigure(line_buffering=True)

ADDON_DIR = Path(__file__).resolve().parents[1] / "addon"
sys.path.insert(0, str(ADDON_DIR))

import FreeCAD  # noqa: E402

from FreeCADAIMCP.context import OperationContext  # noqa: E402
from FreeCADAIMCP.operations import get_handlers  # noqa: E402

handlers = get_handlers()
ctx = OperationContext()


def call(method: str, **params):
    result = handlers[method](ctx, params)
    print(f"{method}: ok")
    return result


print("methods:", len(handlers))
print("FreeCAD:", ".".join(FreeCAD.Version()[:3]))

doc_info = call("document.create", name="Smoke", label="AI MCP Smoke")
doc = FreeCAD.ActiveDocument

box = call("primitive.create", kind="box", length=10, width=8, height=6, name="Box")
assert box["shape"]["volume"] > 0

cylinder = call("primitive.create", kind="cylinder", radius=3, height=12, name="Cylinder", position=[15, 4, 0])
assert cylinder["shape"]["volume"] > 0

call("body.create", name="Body")
call("sketch.create", body="Body", name="Profile", plane="XY")
call(
    "sketch.add_geometry",
    sketch="Profile",
    geometry=[{"type": "rectangle", "corner1": [0, 0], "corner2": [20, 10]}],
)
call(
    "sketch.add_constraint",
    sketch="Profile",
    constraints=[
        {"type": "distance_x", "geometry1": 0, "point1": 1, "geometry2": 0, "point2": 2, "value": 20.0},
        {"type": "distance_y", "geometry1": 1, "point1": 1, "geometry2": 1, "point2": 2, "value": 10.0},
    ],
)
sketch_info = call("sketch.validate", sketch="Profile")
assert sketch_info["solve"]["solve_code"] == 0

pad = call("partdesign.pad", sketch="Profile", length=5, name="Pad")
pad_volume = pad["feature"]["shape"]["volume"]
assert pad_volume > 0

fillet = call("partdesign.fillet", base="Pad", edges=[1, 2], radius=1.0, name="Fillet")
assert fillet["feature"]["shape"]["volume"] < pad_volume

moved = call("transform.move", object="Box", vector=[10, 0, 0], relative=False)
assert moved["placement"]["position"] == [10.0, 0.0, 0.0]

call("transform.rotate", object="Box", axis=[0, 0, 1], angle_deg=45, relative=False)

cut = call("boolean.operate", operation="cut", base="Box", tool="Cylinder", name="Cut")
assert cut["feature"]["shape"]["volume"] > 0

scene = call("scene.summary", include_shape=True)
assert any(item["name"] == "Box" for item in scene["objects"])

step_path = os.path.join(tempfile.gettempdir(), "freecad_ai_mcp_smoke.step")
exported = call("export.file", path=step_path, objects=["Pad"], overwrite=True)
assert os.path.exists(step_path) and os.path.getsize(step_path) > 0

stl_path = os.path.join(tempfile.gettempdir(), "freecad_ai_mcp_smoke.stl")
call("export.file", path=stl_path, objects=["Pad"], overwrite=True)
assert os.path.exists(stl_path) and os.path.getsize(stl_path) > 0

count_before = len(doc.Objects)
preview = call("primitive.create", kind="sphere", radius=2, dry_run=True)
assert preview["_transaction"]["mode"] == "preview"
assert len(doc.Objects) == count_before, "dry_run must roll back created objects"

call("transaction.begin", label="smoke")
call("primitive.create", kind="torus", radius=8, radius2=2, name="TorusTemp")
assert doc.getObject("TorusTemp") is not None
call("transaction.rollback")
assert doc.getObject("TorusTemp") is None

call("primitive.create", kind="torus", radius=8, radius2=2, name="TorusDelete")
call("object.delete", name="TorusDelete", confirm=True)
assert doc.getObject("TorusDelete") is None

props = call("object.properties", name="Box")
assert any(p["name"] == "Length" for p in props["properties"])
call("object.set_property", name="Box", property="Length", value=12.0)
assert abs(float(doc.getObject("Box").Length) - 12.0) < 1e-6

save_path = os.path.join(tempfile.gettempdir(), "freecad_ai_mcp_smoke.FCStd")
saved = call("document.save", path=save_path, overwrite=True)
assert saved["saved"] and os.path.exists(save_path)

call("document.close", confirm=True)
print("SMOKE_OK", save_path)
