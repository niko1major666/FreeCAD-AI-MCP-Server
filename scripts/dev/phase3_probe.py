"""Phase 3 probe: FreeCAD 1.0 Assembly/Joint API, headless FreeCADCmd only.

Run from the repo root with a RELATIVE script path (FreeCADCmd mangles
non-ASCII absolute paths):

    D:\\freecad\\bin\\freecadcmd.exe scripts/dev/phase3_probe.py

Env vars:
    FC_PROBE_LOG   raw log path (default: docs/phase3_probe.log)
    FC_PROBE_MAX   max log lines kept per section dump (default 80)

No GUI, no Part.makeBox public mapping, no drawing. Each probe is
self-contained (own document) and failures are recorded, not raised.
"""
from __future__ import annotations

import json
import os
import sys
import traceback

MAX_LIST = 40
MAX_REPR = 200
MAX_LOG_BYTES = 400_000


def _short(value, limit=MAX_REPR):
    try:
        text = repr(value)
    except Exception as exc:  # pragma: no cover - defensive
        return "<repr failed: %s>" % exc
    text = text.replace("\n", " ").replace("\r", " ")
    return text if len(text) <= limit else text[:limit] + "..."


class Probe:
    def __init__(self):
        self.lines = []
        self.summary = []

    def log(self, fmt, *args):
        text = fmt if not args else (fmt % args)
        self.lines.append(str(text))

    def section(self, title):
        self.log("")
        self.log("=== %s ===" % title)

    def record(self, probe_name, payload=None, error=None):
        entry = {"probe": probe_name, "ok": error is None}
        if error is not None:
            entry["error"] = error
        if payload is not None:
            entry["result"] = payload
        self.summary.append(entry)

    def dump(self, label, payload, limit=30000):
        text = json.dumps(payload, default=str, sort_keys=True)
        if len(text) > limit:
            text = text[:limit] + "...<truncated>"
        self.log("%s = %s" % (label, text))


def run(probe, name, fn):
    probe.section(name)
    try:
        payload = fn(probe)
        probe.record(name, payload)
        if payload is not None:
            probe.dump("RESULT", payload)
    except Exception as exc:
        detail = "%s: %s" % (type(exc).__name__, exc)
        probe.record(name, error=detail)
        probe.log("ERROR %s" % detail)
        probe.log(traceback.format_exc())


def ensure_doc(name):
    import FreeCAD

    if FreeCAD.ActiveDocument is not None and FreeCAD.ActiveDocument.Name == name:
        FreeCAD.closeDocument(name)
    return FreeCAD.newDocument(name)


def safe_close(name):
    import FreeCAD

    try:
        if name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(name)
    except Exception:
        pass


def props(obj, only=None):
    out = []
    names = list(getattr(obj, "PropertiesList", []) or [])
    if only is not None:
        names = [n for n in names if n in only]
    for name in names[:120]:
        try:
            value = getattr(obj, name)
        except Exception as exc:
            out.append("%s=<error %s>" % (name, exc))
            continue
        try:
            ptype = obj.getTypeIdOfProperty(name)
        except Exception:
            ptype = "?"
        out.append("%s:%s=%s" % (name, ptype, _short(value)))
    return out


def enums(obj, prop):
    try:
        return list(obj.getEnumerationsOfProperty(prop))
    except Exception as exc:
        return ["<error %s>" % exc]


def try_call(label, fn, *args):
    """Call fn(*args); on TypeError retry without args. Record outcome."""
    try:
        return True, fn(*args), label
    except TypeError as exc:
        try:
            return True, fn(), "%s (no-arg retry after TypeError)" % label
        except Exception as exc2:
            return False, "%s: %s" % (type(exc2).__name__, exc2), label
    except Exception as exc:
        return False, "%s: %s" % (type(exc).__name__, exc), label
 


def interesting(obj, needles):
    names = [n for n in dir(obj) if not n.startswith("_")]
    return [n for n in names if any(k in n.lower() for k in needles)]


CTX = {}


def probe_a_discovery(probe):
    """A: module/type discovery, joint creation strategies, solver entry points."""
    import FreeCAD

    out = {
        "freecad_version": ".".join(FreeCAD.Version()[:3]),
        "gui": bool(FreeCAD.GuiUp),
    }
    try:
        import Assembly

        out["assembly_module"] = getattr(Assembly, "__file__", "<no file>")
        out["assembly_names"] = [n for n in dir(Assembly) if not n.startswith("_")][:MAX_LIST]
        out["solve_names"] = interesting(Assembly, ("solv",))
        out["ground_names"] = interesting(Assembly, ("ground",))
        out["joint_names"] = interesting(Assembly, ("joint",))
    except Exception as exc:
        out["assembly_module_error"] = "%s: %s" % (type(exc).__name__, exc)

    try:
        import JointObject

        out["joint_object_module"] = getattr(JointObject, "__file__", "<no file>")
        out["joint_object_names"] = [n for n in dir(JointObject) if not n.startswith("_")][:MAX_LIST]
    except Exception as exc:
        out["joint_object_module_error"] = "%s: %s" % (type(exc).__name__, exc)

    doc = ensure_doc("ProbeDiscovery")
    created = {}
    for type_id in (
        "Assembly::AssemblyObject",
        "Assembly::JointGroup",
        "Assembly::Joint",
        "Assembly::GroundedJoint",
        "Assembly::PlaneCoincident",
        "Assembly::Axial",
        "App::Part",
        "PartDesign::Body",
    ):
        try:
            obj = doc.addObject(type_id, type_id.split("::")[-1] + "_probe")
            doc.recompute()
            created[type_id] = {
                "Name": obj.Name,
                "TypeId": obj.TypeId,
                "prop_count": len(getattr(obj, "PropertiesList", []) or []),
                "has_jointtype": hasattr(obj, "JointType"),
                "has_addObject": hasattr(obj, "addObject"),
                "has_newObject": hasattr(obj, "newObject"),
                "group": [o.Name for o in (getattr(obj, "Group", []) or [])],
            }
        except Exception as exc:
            created[type_id] = {"error": "%s: %s" % (type(exc).__name__, exc)}
    out["addobject_types"] = created

    asm = doc.getObject("AssemblyObject_probe")
    if asm is not None:
        out["assembly_props"] = props(asm)
        out["assembly_api"] = interesting(asm, ("joint", "solve", "ground", "group", "add"))
    group = doc.getObject("JointGroup_probe")
    if group is not None:
        out["jointgroup_props"] = props(group)
        out["jointgroup_api"] = interesting(group, ("joint", "group", "add", "new"))
    joint = doc.getObject("Joint_probe")
    if joint is not None:
        out["joint_props"] = props(joint)
        out["joint_type_enum"] = enums(joint, "JointType")

    # Joint creation strategies: the first success becomes the canonical recipe.
    strategies = []
    doc2 = ensure_doc("ProbeJointCreate")
    asm2 = doc2.addObject("Assembly::AssemblyObject", "Assembly")
    doc2.recompute()
    jg = None
    for child in getattr(asm2, "Group", []) or []:
        if getattr(child, "TypeId", "") == "Assembly::JointGroup":
            jg = child
    auto_group = jg is not None
    if jg is None:
        jg = doc2.addObject("Assembly::JointGroup", "Joints")
        try:
            asm2.addObject(jg)
        except Exception as exc:
            probe.log("asm2.addObject(JointGroup) failed: %s" % exc)
        doc2.recompute()
    strategies.append({"strategy": "auto JointGroup under AssemblyObject", "auto": auto_group,
                       "jointgroup": getattr(jg, "Name", None)})

    def _via_doc_addobject():
        obj = doc2.addObject("App::FeaturePython", "J3")
        jg.addObject(obj)
        return obj

    candidate_calls = [
        ("group.newObject('App::FeaturePython')", lambda: jg.newObject("App::FeaturePython", "J1")),
        ("group.newObject('Assembly::Joint')", lambda: jg.newObject("Assembly::Joint", "J2")),
        ("doc.addObject('App::FeaturePython')+group.addObject", _via_doc_addobject),
    ]
    for label, fn in candidate_calls:
        entry = {"strategy": label}
        try:
            obj = fn()
            doc2.recompute()
            entry.update(
                {
                    "ok": True,
                    "Name": obj.Name,
                    "TypeId": obj.TypeId,
                    "has_jointtype": hasattr(obj, "JointType"),
                    "has_reference1": hasattr(obj, "Reference1"),
                    "has_objecttoground": hasattr(obj, "ObjectToGround"),
                    "has_setjointtype": hasattr(obj, "setJointType"),
                    "api": interesting(obj, ("joint", "reference", "set")),
                }
            )
            if not hasattr(obj, "JointType"):
                try:
                    import JointObject

                    JointObject.Joint(obj)
                    doc2.recompute()
                    entry["after_jointobject"] = {
                        "has_jointtype": hasattr(obj, "JointType"),
                        "has_setjointtype": hasattr(obj, "setJointType"),
                        "TypeId": obj.TypeId,
                    }
                except Exception as exc:
                    entry["jointobject_error"] = "%s: %s" % (type(exc).__name__, exc)
            if hasattr(obj, "JointType"):
                entry["jointtype_enum"] = enums(obj, "JointType")
                entry["props"] = props(obj)
                CTX.setdefault("joint_probe_name", obj.Name)
                CTX.setdefault("joint_group", jg.Name)
                CTX.setdefault("joint_strategy", label)
        except Exception as exc:
            entry.update({"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)})
        strategies.append(entry)
    out["joint_creation_strategies"] = strategies

    # Solver entry points.
    solver = []
    try:
        import Assembly as AsmMod

        for name in interesting(AsmMod, ("solv",)):
            fn = getattr(AsmMod, name)
            if not callable(fn):
                continue
            ok, value, note = try_call("Assembly.%s" % name, fn, asm2)
            solver.append({"call": note, "ok": ok, "value": _short(value, 300)})
    except Exception as exc:
        solver.append({"call": "import Assembly", "ok": False, "value": str(exc)})
    for name in interesting(asm2, ("solv",)):
        fn = getattr(asm2, name)
        if not callable(fn):
            continue
        ok, value, note = try_call("AssemblyObject.%s" % name, fn)
        solver.append({"call": note, "ok": ok, "value": _short(value, 300)})
    out["solver_entrypoints"] = solver
    CTX["solver_calls"] = [s["call"] for s in solver if s["ok"]]

    return out

def _make_box(doc, name, size=(60.0, 40.0, 8.0), base=(0.0, 0.0, 0.0)):
    import FreeCAD

    box = doc.addObject("Part::Box", name)
    box.Length, box.Width, box.Height = size
    box.Placement = FreeCAD.Placement(FreeCAD.Vector(*base), FreeCAD.Rotation())
    return box


def _make_cylinder(doc, name, radius=6.0, height=40.0, base=(0.0, 0.0, 0.0)):
    import FreeCAD

    cyl = doc.addObject("Part::Cylinder", name)
    cyl.Radius, cyl.Height = radius, height
    cyl.Placement = FreeCAD.Placement(FreeCAD.Vector(*base), FreeCAD.Rotation())
    return cyl


def _face_summary(obj):
    import FreeCAD

    rows = []
    shape = getattr(obj, "Shape", None)
    if shape is None or shape.isNull():
        return rows
    for i, face in enumerate(shape.Faces):
        try:
            center = face.CenterOfMass
        except Exception:
            center = FreeCAD.Vector(0, 0, 0)
        try:
            normal = face.normalAt(0, 0)
        except Exception:
            normal = FreeCAD.Vector(0, 0, 0)
        try:
            surface = type(face.Surface).__name__
        except Exception:
            surface = "?"
        rows.append(
            {
                "face": "Face%d" % (i + 1),
                "surface": surface,
                "area": round(face.Area, 4),
                "center": [round(v, 3) for v in (center.x, center.y, center.z)],
                "normal": [round(v, 3) for v in (normal.x, normal.y, normal.z)],
            }
        )
    return rows


def _pick_face(obj, axis, sign):
    """Return the largest planar face whose normal matches sign*axis."""
    rows = _face_summary(obj)
    best, best_area = None, -1.0
    for row in rows:
        n = row["normal"]
        idx = "xyz".index(axis)
        others = [abs(n[k]) for k in range(3) if k != idx]
        if sign * n[idx] > 0.99 and max(others) < 0.01 and row["area"] > best_area:
            best, best_area = row["face"], row["area"]
    return best, rows


def _set_ref(joint, prop, obj, sub):
    """Try the reference assignment forms FreeCAD 1.0 accepts; return the winner."""
    attempts = []
    for label, value in (
        ("[obj, [sub, '']]", [obj, [sub, ""]]),
        ("[obj, [sub]]", [obj, [sub]]),
        ("(obj, [sub, ''])", (obj, [sub, ""])),
        ("(obj, sub)", (obj, sub)),
    ):
        try:
            setattr(joint, prop, value)
            attempts.append({"form": label, "ok": True})
            return True, attempts
        except Exception as exc:
            attempts.append({"form": label, "ok": False, "error": "%s: %s" % (type(exc).__name__, exc)})
    return False, attempts


def _set_joint_type(joint, type_name):
    attempts = []
    for label, fn in (
        ("joint.JointType = t", lambda: setattr(joint, "JointType", type_name)),
        ("joint.Proxy.setJointType(t)", lambda: joint.Proxy.setJointType(type_name)),
        ("joint.setJointType(t)", lambda: joint.setJointType(type_name)),
    ):
        try:
            fn()
            attempts.append({"form": label, "ok": True})
            return True, attempts
        except Exception as exc:
            attempts.append({"form": label, "ok": False, "error": "%s: %s" % (type(exc).__name__, exc)})
    return False, attempts


def build_assembly(doc_name, boxes=("Plate", "Riser")):
    import FreeCAD

    doc = ensure_doc(doc_name)
    asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
    # GUI CommandCreateAssembly sets Type='Assembly'; JointObject.solveIfAllowed gates on it.
    try:
        asm.Type = "Assembly"
    except Exception:
        pass
    doc.recompute()
    jg = None
    for child in getattr(asm, "Group", []) or []:
        if getattr(child, "TypeId", "") == "Assembly::JointGroup":
            jg = child
    if jg is None:
        jg = doc.addObject("Assembly::JointGroup", "Joints")
        asm.addObject(jg)
    return doc, asm, jg


def add_part(probe, asm, obj):
    out = {"object": obj.Name, "type": obj.TypeId}
    try:
        asm.addObject(obj)
        out["asm_addObject"] = True
    except Exception as exc:
        out["asm_addObject"] = "%s: %s" % (type(exc).__name__, exc)
    out["group"] = [o.Name for o in (getattr(asm, "Group", []) or [])]
    return out


def new_joint(doc, jg, jtype="Fixed"):
    """Canonical 1.0 path: FeaturePython in the group + JointObject.Joint proxy."""
    try:
        import JointObject

        index = JointObject.JointTypes.index(jtype)
        obj = jg.newObject("App::FeaturePython", "Joint")
        JointObject.Joint(obj, index)
        return obj, "JointObject.Joint(obj, %d)" % index
    except Exception as exc:
        obj = doc.addObject("App::FeaturePython", "Joint")
        jg.addObject(obj)
        return obj, "fallback doc.addObject (%s: %s)" % (type(exc).__name__, exc)


def ground_part(jg, obj):
    """Canonical 1.0 grounding: GroundedJoint proxy with ObjectToGround."""
    try:
        import JointObject

        ground = jg.newObject("App::FeaturePython", "GroundedJoint")
        JointObject.GroundedJoint(ground, obj)
        return ground, None
    except Exception as exc:
        return None, "%s: %s" % (type(exc).__name__, exc)


def solve_assembly(probe, asm):
    import Assembly

    attempts = []
    for name in interesting(Assembly, ("solv",)):
        fn = getattr(Assembly, name)
        if not callable(fn):
            continue
        ok, value, note = try_call("Assembly.%s(asm)" % name, fn, asm)
        attempts.append({"call": note, "ok": ok, "value": _short(value, 300)})
        if ok:
            return {"used": note, "value": _short(value, 300), "attempts": attempts}
    for name in interesting(asm, ("solv",)):
        fn = getattr(asm, name)
        if not callable(fn):
            continue
        ok, value, note = try_call("AssemblyObject.%s()" % name, fn)
        attempts.append({"call": note, "ok": ok, "value": _short(value, 300)})
        if ok:
            return {"used": note, "value": _short(value, 300), "attempts": attempts}
    return {"used": None, "attempts": attempts}


def _placement_snapshot(obj):
    p = obj.Placement
    return {
        "position": [round(v, 4) for v in (p.Base.x, p.Base.y, p.Base.z)],
        "axis": [round(v, 4) for v in (p.Rotation.Axis.x, p.Rotation.Axis.y, p.Rotation.Axis.z)],
        "angle_deg": round(p.Rotation.Angle * 57.29577951308232, 3),
    }



def probe_b_fixed(probe):
    """B: two-part native assembly + one Fixed joint + solve."""
    doc, asm, jg = build_assembly("ProbeFixed")
    plate = _make_box(doc, "Plate", base=(0, 0, 0))
    riser = _make_box(doc, "Riser", size=(20, 20, 30), base=(10, 10, 60))
    doc.recompute()
    out = {"jointgroup": jg.Name}
    out["parts"] = [add_part(probe, asm, plate), add_part(probe, asm, riser)]
    doc.recompute()
    top, plate_rows = _pick_face(plate, "z", 1)
    bottom, riser_rows = _pick_face(riser, "z", -1)
    out["faces"] = {"Plate": plate_rows, "Riser": riser_rows}
    out["picked"] = {"plate_top": top, "riser_bottom": bottom}

    ground, ground_error = ground_part(jg, plate)
    doc.recompute()
    out["grounded"] = {
        "object": getattr(ground, "Name", None),
        "error": ground_error,
        "isPartGrounded": _short(getattr(asm, "isPartGrounded", None) and asm.isPartGrounded(plate)),
        "props": props(ground) if ground is not None else [],
    }
    joint, strategy = new_joint(doc, jg, "Fixed")
    doc.recompute()
    out["joint_strategy"] = strategy
    out["joint_before"] = {
        "TypeId": joint.TypeId,
        "has_jointtype": hasattr(joint, "JointType"),
        "jointtype_enum": enums(joint, "JointType"),
    }
    ref1_ok, ref1_attempts = _set_ref(joint, "Reference1", plate, top)
    ref2_ok, ref2_attempts = _set_ref(joint, "Reference2", riser, bottom)
    out["reference1"] = {"ok": ref1_ok, "attempts": ref1_attempts}
    out["reference2"] = {"ok": ref2_ok, "attempts": ref2_attempts}
    doc.recompute()
    try:
        p1 = joint.Proxy.findPlacement(joint, joint.Reference1, 0)
        p2 = joint.Proxy.findPlacement(joint, joint.Reference2, 1)
        joint.Placement1 = p1
        joint.Placement2 = p2
        out["findPlacement"] = {"p1": _short(p1), "p2": _short(p2)}
    except Exception as exc:
        out["findPlacement"] = "%s: %s" % (type(exc).__name__, exc)
    out["joint_type_after"] = getattr(joint, "JointType", "<missing>")
    try:
        joint.Proxy.updateJCSPlacements(joint)
        out["jcs_updated"] = True
    except Exception as exc:
        out["jcs_updated"] = "%s: %s" % (type(exc).__name__, exc)
    out["placements_jcs"] = {
        "Placement1": _short(getattr(joint, "Placement1", None)),
        "Placement2": _short(getattr(joint, "Placement2", None)),
        "Offset1": _short(getattr(joint, "Offset1", None)),
        "Offset2": _short(getattr(joint, "Offset2", None)),
    }
    out["joint_props_after"] = props(joint)
    out["place_before_solve"] = {o.Name: _placement_snapshot(o) for o in (plate, riser)}
    out["solver"] = solve_assembly(probe, asm)
    doc.recompute()
    out["place_after_solve"] = {o.Name: _placement_snapshot(o) for o in (plate, riser)}
    out["assembly_props_after"] = props(asm, only=("Group", "Placement", "Label", "Type"))
    try:
        out["joint_subelements"] = {
            "Reference1": _short(joint.Reference1),
            "Reference2": _short(joint.Reference2),
        }
    except Exception as exc:
        out["joint_subelements"] = "%s: %s" % (type(exc).__name__, exc)
    out["moved"] = {
        plate.Name: out["place_before_solve"][plate.Name] != out["place_after_solve"][plate.Name],
        riser.Name: out["place_before_solve"][riser.Name] != out["place_after_solve"][riser.Name],
    }
    out["solver_second"] = solve_assembly(probe, asm)
    doc.recompute()
    out["place_after_second_solve"] = {o.Name: _placement_snapshot(o) for o in (plate, riser)}
    out["stable"] = out["place_after_solve"] == out["place_after_second_solve"]
    safe_close("ProbeFixed")
    return out


def _joint_attempt(probe, doc_name, type_name, make, refs, props_extra=None):
    """Set one joint type + references, solve, snapshot placements. Never raises."""
    doc, asm, jg = build_assembly(doc_name)
    objects = make(doc)
    doc.recompute()
    entry = {"joint_type": type_name, "doc": doc_name}
    entry["parts"] = [add_part(probe, asm, obj) for obj in objects]
    ground, ground_error = ground_part(jg, objects[0])
    entry["ground"] = {"object": getattr(ground, "Name", None), "error": ground_error}
    joint, strategy = new_joint(doc, jg, type_name)
    doc.recompute()
    entry["joint_strategy"] = strategy
    entry["set_type"] = {"ok": hasattr(joint, "JointType"), "value": type_name}
    entry["type_readback"] = getattr(joint, "JointType", "<missing>")
    entry["refs"] = []
    for idx, (obj_index, sub) in enumerate(refs, start=1):
        ref_ok, ref_attempts = _set_ref(joint, "Reference%d" % idx, objects[obj_index], sub)
        entry["refs"].append({"prop": "Reference%d" % idx, "ok": ref_ok, "attempts": ref_attempts})
    try:
        joint.Placement1 = joint.Proxy.findPlacement(joint, joint.Reference1, 0)
        joint.Placement2 = joint.Proxy.findPlacement(joint, joint.Reference2, 1)
        entry["findPlacement"] = {
            "p1": _short(joint.Placement1),
            "p2": _short(joint.Placement2),
        }
    except Exception as exc:
        entry["findPlacement"] = "%s: %s" % (type(exc).__name__, exc)
    for prop, value in (props_extra or {}).items():
        try:
            setattr(joint, prop, value)
            entry.setdefault("extra_set", []).append({"prop": prop, "ok": True})
        except Exception as exc:
            entry.setdefault("extra_set", []).append(
                {"prop": prop, "ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}
            )
    doc.recompute()
    entry["place_before"] = {o.Name: _placement_snapshot(o) for o in objects}
    entry["solver"] = solve_assembly(probe, asm)
    doc.recompute()
    entry["place_after"] = {o.Name: _placement_snapshot(o) for o in objects}
    entry["error_state"] = _short(getattr(joint, "Error", "<no Error prop>"), 300)
    entry["props"] = props(joint)
    safe_close(doc_name)
    return entry


def probe_c_other_joints(probe):
    """C: plane/parallel + cylindrical/axial candidates, exact errors."""
    out = {}

    def plate_riser(doc):
        return [_make_box(doc, "Plate"), _make_box(doc, "Riser", size=(20, 20, 30), base=(10, 10, 60))]

    def cylinder_pair(doc):
        return [
            _make_cylinder(doc, "Shaft", radius=6.0, height=60.0, base=(0, 0, 0)),
            _make_cylinder(doc, "Boss", radius=6.0, height=20.0, base=(0, 0, 80)),
        ]

    plate_specs = lambda doc: plate_riser(doc)
    # Parallel is the closest native analogue of plane_coincident.
    out["parallel"] = _joint_attempt(
        probe, "ProbeParallel", "Parallel", plate_specs,
        [(0, "Face6"), (1, "Face5")],
    )
    out["distance"] = _joint_attempt(
        probe, "ProbeDistance", "Distance", plate_specs,
        [(0, "Face6"), (1, "Face5")],
        {"Distance": 30.0},
    )
    # Cylindrical / Revolute on the lateral (cylindrical) faces = axial candidate.
    out["cylindrical"] = _joint_attempt(
        probe, "ProbeCylindrical", "Cylindrical", cylinder_pair,
        [(0, "Face2"), (1, "Face2")],
        {"LengthMin": 0.0, "LengthMax": 100.0},
    )
    out["revolute"] = _joint_attempt(
        probe, "ProbeRevolute", "Revolute", cylinder_pair,
        [(0, "Face2"), (1, "Face2")],
    )
    # Ground helper discovery.
    ground = []
    try:
        import Assembly

        for name in interesting(Assembly, ("ground",)):
            ground.append({"name": name, "callable": callable(getattr(Assembly, name, None))})
    except Exception as exc:
        ground.append({"error": "%s: %s" % (type(exc).__name__, exc)})
    out["ground_helpers"] = ground
    return out


def probe_d_placement_fallback(probe):
    """D: plain placement path + interaction with a native assembly."""
    import FreeCAD

    out = {}

    # D1: free part placement is honoured by recompute.
    doc = ensure_doc("ProbePlacementFree")
    box = _make_box(doc, "Block", size=(30, 20, 10))
    doc.recompute()
    before = box.Shape.BoundBox
    box.Placement = FreeCAD.Placement(FreeCAD.Vector(11, 22, 33), FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), 90))
    doc.recompute()
    after = box.Shape.BoundBox
    out["free"] = {
        "placement": _placement_snapshot(box),
        "bbox_before": [round(v, 3) for v in (before.XMin, before.YMin, before.ZMin)],
        "bbox_after": [round(v, 3) for v in (after.XMin, after.YMin, after.ZMin)],
        "bbox_size_after": [round(v, 3) for v in (after.XLength, after.YLength, after.ZLength)],
    }
    safe_close("ProbePlacementFree")

    # D2: App::Part container with children; container placement vs child placement.
    doc = ensure_doc("ProbePlacementPart")
    part = doc.addObject("App::Part", "Rig")
    a = _make_box(doc, "Base", size=(40, 30, 5))
    b = _make_box(doc, "Stud", size=(8, 8, 25), base=(10, 10, 5))
    doc.recompute()
    out["part"] = {"has_shape": hasattr(part, "Shape"), "addObject": True}
    for child in (a, b):
        try:
            part.addObject(child)
        except Exception as exc:
            out["part"].setdefault("errors", []).append("%s: %s" % (type(exc).__name__, exc))
    doc.recompute()
    b.Placement = FreeCAD.Placement(FreeCAD.Vector(10, 10, 5), FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), 45))
    doc.recompute()
    out["part"].update(
        {
            "group": [o.Name for o in part.Group],
            "child_placements": {c.Name: _placement_snapshot(c) for c in (a, b)},
            "part_placement": _placement_snapshot(part),
            "part_shape": _short(getattr(part, "Shape", None), 120),
            "child_bbox": {c.Name: [round(v, 3) for v in (c.Shape.BoundBox.XMin, c.Shape.BoundBox.ZMax)] for c in (a, b)},
        }
    )
    part.Placement = FreeCAD.Placement(FreeCAD.Vector(0, 0, 100), FreeCAD.Rotation())
    doc.recompute()
    out["part"]["after_container_placement"] = {
        "child_placements": {c.Name: _placement_snapshot(c) for c in (a, b)},
        "child_global_bbox": {c.Name: [round(v, 3) for v in (c.Shape.BoundBox.ZMin, c.Shape.BoundBox.ZMax)] for c in (a, b)},
    }
    safe_close("ProbePlacementPart")

    # D3: assembly member placement + solve interaction.
    doc, asm, jg = build_assembly("ProbePlacementAsm")
    plate = _make_box(doc, "Plate")
    riser = _make_box(doc, "Riser", size=(20, 20, 30), base=(10, 10, 60))
    doc.recompute()
    out["asm_members"] = [add_part(probe, asm, plate), add_part(probe, asm, riser)]
    joint, _ = new_joint(doc, jg, "Fixed")
    _set_ref(joint, "Reference1", plate, "Face6")
    _set_ref(joint, "Reference2", riser, "Face5")
    try:
        joint.Proxy.updateJCSPlacements(joint)
    except Exception as exc:
        out["jcs_error"] = "%s: %s" % (type(exc).__name__, exc)
    doc.recompute()
    out["asm_solver"] = solve_assembly(probe, asm)
    doc.recompute()
    out["asm_after_solve"] = {o.Name: _placement_snapshot(o) for o in (plate, riser)}
    riser.Placement = FreeCAD.Placement(FreeCAD.Vector(0, 0, 7), FreeCAD.Rotation())
    doc.recompute()
    out["asm_after_direct_set"] = {o.Name: _placement_snapshot(o) for o in (plate, riser)}
    out["asm_shape_z_after_set"] = round(riser.Shape.BoundBox.ZMin, 3)
    out["asm_solver_second"] = solve_assembly(probe, asm)
    doc.recompute()
    out["asm_after_resolve"] = {o.Name: _placement_snapshot(o) for o in (plate, riser)}
    out["direct_set_survived_resolve"] = out["asm_after_resolve"] == out["asm_after_direct_set"]
    safe_close("ProbePlacementAsm")
    return out


def _write_log(probe):
    target = os.environ.get("FC_PROBE_LOG") or os.path.join("docs", "phase3_probe.log")
    text = "\n".join(probe.lines) + "\n"
    if len(text) > MAX_LOG_BYTES:
        text = text[:MAX_LOG_BYTES] + "\n<log truncated>\n"
    attempts = [target]
    if os.environ.get("FC_PROBE_LOG"):
        attempts.append(os.path.join("docs", "phase3_probe.log"))
    import tempfile

    attempts.append(os.path.join(tempfile.gettempdir(), "phase3_probe.log"))
    for path in attempts:
        try:
            parent = os.path.dirname(path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            with open(path, "w", encoding="utf-8", errors="replace") as handle:
                handle.write(text)
            return path, len(text.encode("utf-8", "replace"))
        except Exception as exc:
            probe.log("log write failed for %s: %s: %s" % (path, type(exc).__name__, exc))
    return None, 0


def main():
    import FreeCAD

    probe = Probe()
    probe.log("phase3_probe | cwd=%s" % os.getcwd())
    probe.log("freecad=%s gui=%s" % (".".join(FreeCAD.Version()[:3]), bool(FreeCAD.GuiUp)))
    run(probe, "A_discovery", probe_a_discovery)
    run(probe, "B_fixed_joint", probe_b_fixed)
    run(probe, "C_other_joints", probe_c_other_joints)
    run(probe, "D_placement_fallback", probe_d_placement_fallback)
    for name in ("ProbeDiscovery", "ProbeJointCreate", "ProbeFixed", "ProbeParallel", "ProbeDistance",
                 "ProbeCylindrical", "ProbeRevolute", "ProbePlacementFree", "ProbePlacementPart",
                 "ProbePlacementAsm"):
        safe_close(name)
    path, size = _write_log(probe)
    print("PHASE3_PROBE_SUMMARY " + json.dumps(probe.summary, default=str)[:6000], flush=True)
    print("PHASE3_PROBE_LOG %s bytes=%d" % (path, size), flush=True)
    if os.environ.get("FC_PROBE_ECHO") == "1":
        print("\n".join(probe.lines), flush=True)
    print("PHASE3_PROBE_DONE", flush=True)


main()
