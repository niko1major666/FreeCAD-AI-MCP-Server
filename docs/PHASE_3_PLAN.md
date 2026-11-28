# Phase 3 Plan — Declarative Assembly (FreeCAD 1.0, headless)

> Status: probe/plan only. No tool or bridge code in this phase.
> Probe script: `scripts/dev/phase3_probe.py`; raw log: `docs/phase3_probe.log`
> Run: `D:\freecad\bin\freecadcmd.exe scripts/dev/phase3_probe.py` (relative path, repo root)

## 1. Method

Four self-contained probes on FreeCAD 1.0.0 rev 39109, `GuiUp=False`, ~27 KB raw log:

| Probe | Content | Log result line |
|---|---|---|
| A | module/type discovery, solver entry points | `RESULT` #1 |
| B | two `Part::Box` parts + `GroundedJoint` + `Fixed` joint + solve twice | `RESULT` #2 |
| C | `Parallel`, `Distance`, `Cylindrical`, `Revolute` on planar/cylindrical faces | `RESULT` #3 |
| D | direct `Placement` path, `App::Part` container, assembly member placement | `RESULT` #4 |

Confirmed by FreeCAD's own shipped sources (not guessed): `Mod/Assembly/JointObject.py`,
`Mod/Assembly/CommandCreateJoint.py`, `Mod/Assembly/CommandSolveAssembly.py`.

## 2. Confirmed API

### 2.1 Document object types (probe A)

| Type id | `doc.addObject` | Notes |
|---|---|---|
| `Assembly::AssemblyObject` | OK | group-like; `Group` auto-contains a `JointGroup` named `Joints` |
| `Assembly::JointGroup` | OK | joint container; also `assembly.newObject(...)` path used by GUI |
| `App::Part` | OK | container, no aggregate `Shape` (see §5) |
| `PartDesign::Body` | OK | accepted as assembly member |
| `Assembly::Joint` | **TypeError** | `'Assembly::Joint' is not a document object type` |
| `Assembly::GroundedJoint` | **TypeError** | same |
| `Assembly::PlaneCoincident` | **TypeError** | same |
| `Assembly::Axial` | **TypeError** | same |

`Assembly` namespace exposes only `AssemblyApp`; there is **no** module-level
`solveAssembly` / `createGroundedJoint` helper. All helpers live in the workbench
modules (`JointObject`, `UtilsAssembly`, `CommandCreateJoint`), which import fine headless.

### 2.2 Creation calls that work (probe B/C)

```python
import FreeCAD, JointObject
asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
asm.Type = "Assembly"                 # GUI CommandCreateAssembly sets this; '' otherwise
jg  = asm.Group[0]                    # auto-created "Joints" JointGroup
asm.addObject(part)                   # accepts Part::Box / Part::Feature / PartDesign::Body

ground = jg.newObject("App::FeaturePython", "GroundedJoint")
JointObject.GroundedJoint(ground, part)          # adds ObjectToGround, Placement

joint = jg.newObject("App::FeaturePython", "Fixed")
JointObject.Joint(joint, 0)                      # index into JointObject.JointTypes
joint.Reference1 = [part, ["Face6", ""]]         # PropertyXLinkSubHidden
joint.Reference2 = [part2, ["Face5", ""]]
status = asm.solve()                             # int; int(0) observed with joints
```

Assignment forms that **fail** for `Reference1/2`: `(obj, "Face6")`, `(obj, ["Face6"])`
as a 2-tuple, plain string. Only the list form `[obj, [sub, ""]]` was accepted.

`asm.isPartGrounded(part)` → `True` after `GroundedJoint` (probe B).
`joint.Proxy.updateJCSPlacements(joint)` and `joint.Proxy.findPlacement(joint, ref, i)`
exist but returned identity placements in the probe (§3).

### 2.3 Joint type mapping (authoritative enum, probe B + `JointObject.py:64-78`)

`Fixed, Revolute, Cylindrical, Slider, Ball, Distance, Parallel, Perpendicular, Angle,
RackPinion, Screw, Gears, Belt` — 13 values, exactly as read back from
`joint.getEnumerationsOfProperty("JointType")`.

| AssemblySpec mate | Native | Status |
|---|---|---|
| `fixed` | `Fixed` + `Reference1/Reference2` (+ `GroundedJoint` on the base part) | object graph verified; **motion not verified** |
| `plane_coincident` | no native type; candidates `Fixed` (rigid) or `Parallel` + `Offset1/Offset2` | joint created, refs accepted, no motion |
| `axial` | `Cylindrical` (rotate + slide) or `Revolute` (rotate only) | joint created, refs accepted, no motion |
| `distance` | `Distance` + `Distance` property (float accepted) | property accepted, no motion |

No `PlaneCoincident` / `Axial` / `Grounded` joint types exist. `Offset1/Offset2` are
`App::PropertyPlacement`, **not** floats: assigning `0.0` raises
`TypeError: type must be 'Matrix' or 'Placement', not float` (probe C, first run).

### 2.4 Solver behaviour (the blocking finding)

| Case | `asm.solve()` | placements changed |
|---|---|---|
| Assembly with parts but no joint (`ProbePlacementAsm`) | `-6` | no |
| `GroundedJoint` + `Fixed` joint, `Type='Assembly'` | `0` (+ `0` on second solve, stable) | **no** (Riser stays `[10,10,60]`) |
| `Parallel` / `Distance` / `Cylindrical` / `Revolute` | `0` | no |

So: `solve()` returns success while the constraint does nothing. `findPlacement()`
returns `Placement [Pos=(0,0,0)]` for every face reference, i.e. the joint coordinate
systems are never derived from the referenced faces in this Python-only recipe. The GUI
instead goes through `UtilsAssembly.findPlacement(ref, ignoreVertex)` with
selection-path references (`"Assembly.Plate.Face6"`) and `setJointConnectors`
(`JointObject.py:601-633`). Native assembly is therefore **created correctly but not
constraining** in the probe's calling convention. This is a product-level fork (§9, F-A).

## 3. Placement path (fallback) — verified

| Check | Result |
|---|---|
| Set `Part::Box.Placement` (30×20×10, 90° about Z at `[11,22,33]`) | recompute honours it: bbox min `[0,0,0] → [-9,22,33]` |
| `App::Part` with two children, child placed at z=5 with 45° | children keep their own placements; `part.Group` lists both |
| Container `App::Part.Placement = [0,0,100]` | child `Shape.BoundBox` **unchanged** (`Base z 0..5`, `Stud z 5..30`) — `App::Part` has no aggregated `Shape`, so global placement must be composed manually |
| Assembly member placement set directly to `[0,0,7]`, then `solve()` | placement survives (`[0,0,7]`, bbox `z=7`, `direct_set_survived_resolve=True`) — the (inert) solver does not fight manual placement |

Consequence: the fallback backend must compute `global = container.Placement * child.Placement`
itself and report explicit per-part placements; it must not read geometry from a container.

## 4. AssemblySpec extension (recommended, additive)

Existing schema (`docs/schemas/assembly_spec.md` §2) stays valid; add optional fields:

```json
{
  "name": "bracket_rig",
  "backend": "auto",
  "parts": [
    {"ref": "plate", "source": "Plate", "grounded": true},
    {"ref": "riser", "source": "Riser"}
  ],
  "mates": [
    {"type": "fixed", "a": "plate:top_face", "b": "riser:bottom_face"},
    {"type": "plane_coincident", "a": "plate:top_face", "b": "riser:bottom_face", "offset": 0.0},
    {"type": "axial", "a": "shaft:hole_axis", "b": "boss:hole_axis", "allow_translation": false},
    {"type": "distance", "a": "plate:top_face", "b": "riser:bottom_face", "value": 30.0}
  ],
  "placements": {"riser": {"position": [10, 10, 8], "axis": [0, 0, 1], "angle_deg": 0}}
}
```

| Field | Type | Why |
|---|---|---|
| `backend` | `"auto" \| "native" \| "placement"` (default `auto`) | explicit fallback for acceptance/tests; no hidden switch |
| `parts[].source` | string, optional | binds a semantic `ref` to an existing document object; defaults to label/name match |
| `mates[].type == "fixed"` | new const | the only native joint verified to construct; also the rigid case of `plane_coincident` |
| `mates[].offset` | number, default `0.0` | scalar gap along the contact normal; the compiler converts it to placement math (native `Offset1/2` are placements, not floats) |
| `mates[].allow_translation` | bool, default `false` | `axial` → `Cylindrical` vs `Revolute` |
| `placements` | optional per-part placement | deterministic input for the fallback backend and for "assemble as modelled" |

Do **not** add raw `Face12`/`Edge3` fields. `source` is an object name, not topology.

## 5. Public MCP tools and bridge methods (minimal set)

| MCP tool | bridge method | Input | Output (`data`) |
|---|---|---|---|
| `assembly_create` | `assembly.create` | compiled `AssemblySpec` (`parts[]`, `joints[]`, `backend`, `placements[]`) | `assembly`, `parts`, `joints`, `backend`, `solver{status,backend}` |
| `assembly_add_joint` | `assembly.add_joint` | `{assembly, joint}` compiled | `joint`, `placements`, `objects_created/modified` |
| `assembly_solve` | `assembly.solve` | `{assembly, store_prev?}` | `solver{status,backend}`, `placements` |
| `assembly_inspect` | `assembly.inspect` | `{assembly}` | `type`, `parts[{ref,source,grounded,placement}]`, `joints[{name,type,refs}]`, `solver` |
| `assembly_list` | `assembly.list` | `{}` or `{document}` | `assemblies[{name,label,parts,joints,backend}]` |

- Drop `assembly_add_part` for Phase 3: parts must already exist (`model_create` emits one
  Body per call, PROGRESS §3), so "adding a part" is just `parts[]` + `source`.
- Use `assembly_add_joint` (not `assembly_add_mate`): one name for one operation, matching
  the existing `domain_action` convention and `docs/ARCHITECTURE_PROMPT.md:97-100`.
- Handlers live in `bridge/FreeCADMCPBridge/assembly.py`, imported at the end of
  `operations.py` next to `model` (`operations.py:71-75`), registered with `@method("assembly.create")`.
- Envelope unchanged (`docs/bridge-contract.md` §5): `ok`, `objects_created`,
  `objects_modified`, `warnings`, `next_actions`, `data`; errors carry `suggestion` + `retryable`.
- The bridge executes only the compiled payload: no selector resolution, no subelement
  strings from the LLM, no `Part.makeBox`-level mapping.

Native creation recipe (must be reproduced exactly, probe B):

```python
asm.Type = "Assembly"                     # without it the solver's solveIfAllowed gate skips
jg = [c for c in asm.Group if c.TypeId == "Assembly::JointGroup"][0]
ground = jg.newObject("App::FeaturePython", "GroundedJoint"); JointObject.GroundedJoint(ground, base)
joint  = jg.newObject("App::FeaturePython", "Fixed"); JointObject.Joint(joint, index)
joint.Reference1 = [base, ["Face6", ""]]
joint.Reference2 = [moving, ["Face5", ""]]
status = asm.solve()                      # int
```

Headless must skip all `ViewProvider*` calls (`ViewProviderGroundedJoint`, `ViewProviderJoint`);
they need `GuiUp`. Probe A confirms `Assembly` only exposes `AssemblyApp`, so helpers must be
imported from `JointObject` directly.

## 6. Semantic selector strategy

Grammar: `<part_ref>:<port>` where `part_ref` matches `parts[].ref` (never a document name).
Ports are compile-time predicates over geometry, resolved before the bridge call:

| Port | Predicate | Emits |
|---|---|---|
| `top_face` / `topmost_planar_face` | planar face, `normal ≈ +Z`, largest area | `[obj, ["FaceN", ""]]` |
| `bottom_face` / `bottommost_planar_face` | planar face, `normal ≈ -Z`, largest area | same |
| `mount_face:<name>` | planar face whose centroid matches a named feature from `FeatureSpec` | same |
| `hole_axis` | cylindrical face, axis direction, smallest radius, largest length | `[obj, ["FaceN", ""]]` + axis/point in `data` |
| `cylindrical_face` | widest cylindrical face | same |
| `pin_axis` | cylindrical face of the named feature | same |

Resolution pipeline (Phase 3 compiler):

1. `assembly_inspect`-style read of each `source` object → per-face `{index, surface,
   area, centroid, normal, axis, radius}` (probe already produces this from `Shape.Faces`).
2. Apply the predicate; on ambiguity rank by area (planes) or radius/length (cylinders) and
   attach `warnings: ["AMBIGUOUS_SELECTOR", ...candidates]`.
3. Emit `{object, subelement: "FaceN"}` into the bridge payload; the LLM never sees `FaceN`
   in inputs *or* in tool schemas — only in `data.evidence` when a warning fires.
4. 0 matches → `INVALID_SELECTOR` (compiler error, no bridge call) with `suggestion` naming
   the available ports of that part.
5. Resolve again on every `assembly_solve` (topology can change after recompute); cache key
   is `(source, shape_sha or shape_hash)`.

## 7. Native vs placement decision rule

```
native_ok(joint_type) :=
    assembly.Type == "Assembly"
    and GroundedJoint exists for every grounded part
    and all joint.Reference1/2 resolve to exactly one face
    and asm.solve() == 0
    and at least one non-grounded part moved (|Δposition| > 1e-6 or |Δangle| > 1e-6)
```

| Spec `backend` | Behaviour |
|---|---|
| `native` | build joints, run `native_ok`; on failure return `ok:false`, `solver.status:"not_converged"`, `warnings:["NATIVE_SOLVE_INERT"]` and **do not** silently fall back |
| `placement` | skip native entirely; deterministic placement math |
| `auto` (default) | try native only if `native_ok` passes the pre-check; otherwise placement + `warnings:["ASSEMBLY_BACKEND_PLACEMENT"]` |

Because probe B/C show `solve() == 0` **without** motion, `auto` currently resolves to
`placement` on this machine. The rule stays data-driven so the native path turns on the
moment the joint-coordinate-system problem is solved and the movement assertion passes.

Placement solver (deterministic, declaration order):
1. Grounded parts keep their `Placement` (or `placements[ref]` if given).
2. For each mate, build a frame from each port: origin = face centroid (or axis point),
   `z` = face normal (or axis). Target frame = parent frame, child frame mirrored when
   `reverse`/plane-coincident, translated by `offset` along the normal.
3. `child.Placement = target_frame * child_frame.inverse()`; for `axial` leave the
   translation along the axis free unless `length`/`placements` pins it.
4. Recompute, then verify contact: coplanarity `|n1·(c2-c1)| <= tol`, axis collinearity
   `angle <= tol`, gap `|offset - d| <= tol`.
5. Report `solver{status, backend:"placement_fallback", iterations:0}`, plus
   `warnings:["PLACEMENT_FALLBACK_NO_DOF"]` when the mate would have left a DOF open.

## 8. Acceptance / test plan

| # | Test | Gate |
|---|---|---|
| 1 | Two `Part::Box` parts, `GroundedJoint` on base, one `Fixed` mate, `backend:"auto"` | assembly + GroundedJoint + Joint exist; `assembly_inspect` lists 2 parts / 1 joint; riser bottom face coincides with plate top face (`|z_diff| <= 1e-6`); `solver.backend` reported |
| 2 | `plane_coincident` (offset 0 and offset 5) | coplanar within 1e-6; offset honoured along the normal; `reverse` flips the normal |
| 3 | `axial` with `allow_translation:false` / `true` | axes collinear (`angle <= 1e-6`); translation DOF open only when allowed |
| 4 | `backend:"native"` on this build | returns `ok:false` + `NATIVE_SOLVE_INERT` **or** passes with measured motion; never a silent success |
| 5 | `backend:"placement"` | placements match expected values; `solver.backend == "placement_fallback"`; no joint objects created |
| 6 | Invalid selector `part:plate:sideways_face` | `INVALID_SELECTOR`, no bridge call, `suggestion` lists available ports, `retryable:true` |
| 7 | Ambiguous selector (two equal planar faces) | warning `AMBIGUOUS_SELECTOR` with candidates, deterministic winner |
| 8 | `assembly_inspect` after recompute | placements match `Part.Placement` read back from the document |
| 9 | Envelope/contract | `objects_created`/`objects_modified` populated; unknown bridge method → `-32601`; no raw `FaceN` in any tool schema |

Fixtures: two boxes 60×40×8 / 20×20×30 (probe B), cylinder pair Ø12×60 / Ø12×20 (probe C).
Headless-only (`freecadcmd`), asserted through `AssemblyObject.solve()` + `Shape.BoundBox`,
not through GUI.

## 9. Open questions / risks

> **Phase 3 decision (provisional, 2026-11-28):** adopt the recommended **placement-first**
> route. Phase 3 ships `backend=placement` with rigid `Fixed` mates; native joints are
> deferred to Phase 3.5 and may only be enabled after a movement assertion. F-C: assemble
> existing objects only. F-B: `plane_coincident` = rigid `Fixed`; `allow_slide` deferred.
> The user was asked to choose; the question timed out after 5 minutes, so this reversible
> default is recorded here. Override by changing this block and the `backend` default.

**F-A (product-level fork, blocks native backend).** Native joints construct but do not
constrain: `solve()` returns 0 with zero placement change and `findPlacement()` returns
identity for every face reference. Root causes to test, in order: (a) reference must be a
selection-path string (`"Assembly.Plate.Face6"`), (b) `UtilsAssembly.findPlacement` needs a
vertex-qualified subelement (`["Face6", "Vertex1"]`), (c) joint coordinate systems must be
assigned via `joint.Proxy.setJointConnectors(joint, [ref1, ref2])` rather than direct
`Reference1/2`. Decision needed: spend a Phase 3 spike on GUI parity, or ship
`placement_fallback` as the Phase 3 backend and defer native to Phase 3.5. Recommendation:
ship the fallback (it is verified) and gate native behind `native_ok`.

**F-B (semantic fork).** `plane_coincident` can mean rigid (`Fixed`) or sliding
(`Parallel` + placement offset). The two choices change what the spec allows and what
`assembly_inspect` reports. Recommendation: `plane_coincident` → `Fixed` when `offset == 0`
and no sliding is implied; expose `allow_slide` only if a real use case appears.

**F-C (scope fork).** Phase 3 assembles **existing** objects only (`parts[].source`), it does
not create geometry. If product wants `assembly_create` to also create parts, that conflicts
with the Phase 2 decision "one PartDesign Body per `model_create`" and needs a new tool.

Risks:
- `Reference1/2` store absolute document paths (`Assembly.Plate.Face6`); renaming or
  re-parenting a part silently breaks joints → the compiler must re-resolve and verify
  `Reference1[0] is obj` before solving, and return `STALE_REFERENCE` otherwise.
- Face numbering is not stable across recompute; every solve must re-resolve selectors.
- `Offset1/Offset2` are `App::PropertyPlacement`; a scalar offset from the spec must be
  converted, never assigned directly (`TypeError: type must be 'Matrix' or 'Placement'`).
- Native path needs `JointObject`/`UtilsAssembly` imports, which pull workbench modules; keep
  them inside the assembly handler and never import them at bridge start-up.
- `App::Part` does not aggregate shapes; any "assembly shape" / export must compose children
  explicitly (matters for Phase 4 drawing).
- No GUI/`ViewProvider*` calls headless; a `GuiUp` guard is mandatory to keep the same file
  usable in GUI mode later.
