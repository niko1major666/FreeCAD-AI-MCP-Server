"""Probe FreeCAD 1.0 API surface used by the AI operation layer.

Run with:
    D:\\freecad\\bin\\freecadcmd.exe scripts\\probe_freecad.py
"""
import os
import sys
import tempfile
import traceback

sys.stdout.reconfigure(line_buffering=True)


def section(name):
    print("\n=== %s ===" % name)


section("version")
import FreeCAD  # noqa: E402

print("version", FreeCAD.Version())
print("guiup", FreeCAD.GuiUp)

section("qt")
for mod in ("PySide6", "PySide2"):
    try:
        m = __import__(mod)
        print(mod, getattr(m, "__version__", "?"))
    except Exception as exc:  # pragma: no cover - environment probe
        print(mod, "ERR", repr(exc))

section("document")
doc = FreeCAD.newDocument("Probe")
print("doc", doc.Name, "modified", doc.isModified() if hasattr(doc, "isModified") else "NO isModified")
print("undo attr", hasattr(doc, "undo"), "redo attr", hasattr(doc, "redo"))

section("transaction nesting")
doc.openTransaction("outer")
doc.openTransaction("inner")
cyl = doc.addObject("Part::Cylinder", "Cyl")
cyl.Radius = 2
cyl.Height = 5
doc.recompute()
print("after inner add", [o.Name for o in doc.Objects])
doc.abortTransaction()
doc.recompute()
print("after abort inner", [o.Name for o in doc.Objects])
doc.abortTransaction()
doc.recompute()
print("after abort outer", [o.Name for o in doc.Objects])

section("primitive")
box = doc.addObject("Part::Box", "Box")
box.Length = 10
box.Width = 8
box.Height = 6
doc.recompute()
print("box volume", box.Shape.Volume, "bbox", box.Shape.BoundBox)

section("partdesign body/sketch")
import Part  # noqa: E402
import Sketcher  # noqa: E402

body = doc.addObject("PartDesign::Body", "Body")
print("body origin", body.Origin, [f.Name for f in body.Origin.OriginFeatures])
sk = body.newObject("Sketcher::SketchObject", "Sketch")
print("sketch support attr", hasattr(sk, "Support"), "attachment before", getattr(sk, "AttachmentSupport", None), "mapmode", sk.MapMode)
planes = [f for f in body.Origin.OriginFeatures if f.TypeId == "App::Plane"]
print("origin features", [(f.Name, f.TypeId) for f in body.Origin.OriginFeatures])
print("planes", [(f.Name, f.TypeId) for f in planes])
xy = next((f for f in planes if "XY" in f.Name), planes[0])
print("xy", xy.Name, xy.TypeId)
for mode in ("FlatFace", "ObjectXY"):
    try:
        sk.AttachmentSupport = [(xy, "")]
        sk.MapMode = mode
        doc.recompute()
        print("attached with", mode, "->", getattr(sk, "AttachmentSupport", None), sk.MapMode, sk.Placement)
        break
    except Exception:
        traceback.print_exc()

section("sketch geometry")
lines = [
    Part.LineSegment(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(10, 0, 0)),
    Part.LineSegment(FreeCAD.Vector(10, 0, 0), FreeCAD.Vector(10, 10, 0)),
    Part.LineSegment(FreeCAD.Vector(10, 10, 0), FreeCAD.Vector(0, 10, 0)),
    Part.LineSegment(FreeCAD.Vector(0, 10, 0), FreeCAD.Vector(0, 0, 0)),
]
for line in lines:
    sk.addGeometry(line, False)
import Sketcher as Sk  # noqa: E402

sk.addConstraint(Sk.Constraint("Coincident", 0, 2, 1, 1))
sk.addConstraint(Sk.Constraint("Coincident", 1, 2, 2, 1))
sk.addConstraint(Sk.Constraint("Coincident", 2, 2, 3, 1))
sk.addConstraint(Sk.Constraint("Coincident", 3, 2, 0, 1))
sk.addConstraint(Sk.Constraint("Horizontal", 0))
sk.addConstraint(Sk.Constraint("Vertical", 1))
sk.addConstraint(Sk.Constraint("Horizontal", 2))
sk.addConstraint(Sk.Constraint("Vertical", 3))
sk.addConstraint(Sk.Constraint("DistanceX", 0, 1, 0, 2, 10.0))
sk.addConstraint(Sk.Constraint("DistanceY", 1, 1, 1, 2, 10.0))
doc.recompute()
print("sketch geom", sk.GeometryCount, "constraints", sk.ConstraintCount, "solve", sk.solve())

section("pad")
pad = body.newObject("PartDesign::Pad", "Pad")
pad.Profile = sk
pad.Length = 5
doc.recompute()
print("pad shape", pad.Shape, "volume", pad.Shape.Volume if pad.Shape else None)

section("export")
out = os.path.join(tempfile.gettempdir(), "probe_export.step")
try:
    import Import  # noqa: E402

    Import.export([pad], out)
    print("step exists", os.path.exists(out), os.path.getsize(out) if os.path.exists(out) else 0)
except Exception:
    traceback.print_exc()

section("save/close")
path = os.path.join(tempfile.gettempdir(), "probe_doc.FCStd")
doc.saveAs(path)
print("saved", os.path.exists(path))
FreeCAD.closeDocument(doc.Name)

section("done")
