# Project Progress / Session State

## 1. Current state

- Phase 1–21 complete; v0.4.0 release (DXF/SVG/PDF/扫描线稿).
- **Phase 13–21**: `0.4.0`; multiple DXF profiles → multiple Bodies;
  per-profile extrusion heights; SVG/PDF vector import + filters; PDF clip; raster silhouette/line-art.
- Tests: `python -m pytest` → **263 passed**.
- Phase 12 acceptance: `PHASE_12_ACCEPTANCE_OK`; Phase 13 acceptance: `PHASE_13_ACCEPTANCE_OK`;
  Phase 15/16/19/20/21 acceptance scripts pass.
- Wheel/sdist verification: `RELEASE_VERIFY_OK 0.4.0`.
- Clean environment check: fresh venv + `pip install -e ".[dev]"` + import + 179 tests OK.
- Repository: `D:\cline桌面端\FreeCAD-AI-MCP-Server`; branch `main`.
- Bridge modes: headless (`freecadcmd`) for modeling/assembly/DXF; GUI (`freecad.exe`, including
  offscreen) for TechDraw view projection and PDF/SVG export.

## 2. Commit / CI evidence

| Phase | Commit | CI |
|---|---|---|
| 1 | `aaa0400` | — |
| 2 | `f5c4f11` | `46151048374` success |
| 3A | `9642e6b` | included in 3B push |
| 3B | `0b07166` | `46155739963` success |
| 3C | `74e184d` | `46155844935` success |
| 3.5 | `2c6087a` | `46159430029` success |
| 4A | `270d600` | `46156477795` success |
| 4B/4C | `117550f` | `46156936049` success |
| 5 | `e5acb88` | `46157296788` success |
| 6 | `b7602da` | `46157916372` success |
| 7 | `42973a2` | `46158490492` success |
| 8 | `7a0f09e` | `46160063437` success |
| 9 | `15e0429` | `46160546604` success |
| 10 | `5088d41` | `46161169489` success |
| 11 | `b86fb57` | `46161591262` success (build + 3.11/3.12/3.13) |
| 12 | `f4c9d00` | `46161812610` success (audit) |

## 3. Phase artifacts

### Phase 1 — bridge + read-only
- Bridge: `bridge/FreeCADMCPBridge/{bridge_server,client_session,dispatcher,headless_dispatcher}.py`
- Tools: `bridge_ping`, `bridge_status`, `document_list`, `document_inspect`
- Contract: `docs/bridge-contract.md`

### Phase 2 — FeatureSpec prismatic
- Schema/compiler: `docs/schemas/feature_spec.{md,json}`, `src/freecad_ai_mcp/compiler/*`
- Tools/bridge: `src/freecad_ai_mcp/tools/model_tools.py`, `bridge/FreeCADMCPBridge/model.py`
- Acceptance: `scripts/acceptance_phase2.py` → `PHASE_2_ACCEPTANCE_OK`
- Report: `docs/PHASE_2_REPORT.md`

### Phase 3 — placement-first assembly
- Schema/compiler: `docs/schemas/assembly_spec.{md,json}`, `compiler/assembly_*.py`
- Bridge/tools: `bridge/FreeCADMCPBridge/assembly.py`, `tools/assembly_tools.py`
- Acceptance: `scripts/acceptance_phase3.py` → `PHASE_3_ACCEPTANCE_OK`
- Report: `docs/PHASE_3_REPORT.md`
- Phase 3.5 native fixed/plane is enabled; see below.

### Phase 3.5 — native Assembly joints
- Compiler: `backend=native`, fixed/plane offset=0, grounded + face subelement required
- Bridge: GroundedJoint + Fixed joint via `setJointConnectors`; `AssemblyObject.solve()`
- Acceptance: `scripts/acceptance_phase3_native.py` → `PHASE_3_5_ACCEPTANCE_OK`
- Report: `docs/PHASE_3_5_REPORT.md`

### Phase 4 — declarative TechDraw
- Schema/compiler: `docs/schemas/drawing_spec.{md,json}`, `compiler/drawing_*.py`
- Bridge/tools: `bridge/FreeCADMCPBridge/drawing.py`, `tools/drawing_tools.py`
- Acceptance: `scripts/acceptance_phase4.py` → `PHASE_4_ACCEPTANCE_OK` (headless + offscreen GUI)
- Report: `docs/PHASE_4_REPORT.md`
- PDF/SVG require GUI; dimensions are best-effort `partial`.

### Phase 5 — packaging / examples
- `scripts/setup.ps1`, `scripts/start.ps1`, `scripts/start_gui.ps1`, `scripts/gui_bridge.py`
- `examples/README.md` + `examples/specs/{plate,riser,assembly,drawing}.json`
- `tests/test_examples.py`
- Report: `docs/PHASE_5_REPORT.md`

### Phase 6 — model_modify + Body reuse
- Patch compiler: `src/freecad_ai_mcp/compiler/feature_patch.py`
- Bridge: `model.modify` / `model.spec` in `bridge/FreeCADMCPBridge/model.py`; `MCPFeatureSpec` metadata
- Tools: `model_modify`, `model_create(reuse=true)`, `model_inspect.feature_spec`
- Acceptance: `scripts/acceptance_phase6.py` → `PHASE_6_ACCEPTANCE_OK`
- Report: `docs/PHASE_6_REPORT.md`

### Phase 7 — revolved + boolean
- Schema/compiler: `docs/schemas/feature_spec.{md,json}`, `compiler/plan.py` (revolve/fuse/common/cut)
- Bridge: `_add_revolution`, `_create_boolean` in `bridge/FreeCADMCPBridge/model.py`
- Examples: `examples/specs/bushing.json`, `boolean_fuse.json`
- Acceptance: `scripts/acceptance_phase7.py` → `PHASE_7_ACCEPTANCE_OK`
- Report: `docs/PHASE_7_REPORT.md`

### Phase 8 — usability
- Prompts: `src/freecad_ai_mcp/prompts.py` (model_plate / modify_part / assembly_bracket / drawing_part / natural_language_demo)
- Resources: `docs://error-codes`, `examples://readme`, `examples://specs`
- Error guide: `docs/ERRORS.md`
- Acceptance: `scripts/acceptance_phase8.py` → `PHASE_8_USABILITY_OK`
- Report: `docs/PHASE_8_REPORT.md`

### Phase 9 — lofted / multi-hole / chained boolean
- Schema/compiler: `docs/schemas/feature_spec.{md,json}` (`offset`, `loft`, boolean `name`/chains)
- Bridge: `_add_loft`, chained `_create_boolean`, sketch offsets in `_add_sketch`
- Examples: `examples/specs/loft.json`, `plate_two_holes.json`
- Acceptance: `scripts/acceptance_phase9.py` → `PHASE_9_ACCEPTANCE_OK`
- Report: `docs/PHASE_9_REPORT.md`

### Phase 10 — drawing depth
- Schema/compiler: `dimension_requests`, explicit dimension validation, `dimensions_detail`
- Bridge: `getEdgeByIndex` circle dimensions (Diameter/Radius), auto hole diameters, multi-page
- Acceptance: `scripts/acceptance_phase10.py` → `PHASE_10_ACCEPTANCE_OK`
- Report: `docs/PHASE_10_REPORT.md`

### Phase 11 — release engineering
- Version 0.2.0; MIT LICENSE; CHANGELOG; `scripts/build_release.ps1 -Verify`
- CI: Python 3.11/3.12/3.13 matrix + build job
- Wheel/sdist: `dist/freecad_ai_mcp-0.2.0-py3-none-any.whl` / `.tar.gz`
- Report: `docs/PHASE_11_REPORT.md`; guide: `docs/RELEASING.md`

### Phase 12 — DXF drawing import (single-view 2.5D)
- New `line`/`arc` FeatureSpec geometry with `loop` ids; bridge adds Coincident constraints.
- New pure-Python `wire` helpers, DXF parser (`ezdxf`), outer/hole classification, SVG preview.
- New MCP tools `drawing_analyze` / `drawing_import`; `drawing_to_3d` Prompt; resource
  `docs://drawing-import`.
- Example: `examples/dxf/plate_with_holes.dxf`; acceptance: `scripts/acceptance_phase12.py`.
- Verified: 100×60×10 plate + 2×Ø10 holes, volume 58429.203673 mm³;
  `model_modify(height=20)` → 116858.407346 mm³.
- Limitation: one outer profile, no nested islands, no multi-view/PDF/image reconstruction.
- Report: `docs/PHASE_12_REPORT.md`.

### Phase 13 — DXF multi-profile / multi-Body
- Parser returns `Profile(outer + holes)[]`; multiple outer profiles no longer error.
- `drawing_import(profiles="all")` creates one Body per profile; `_01/_02` suffixes;
  `profiles="first"` preserves Phase 12 behavior.
- `drawing_analyze` adds `profile_count` and `profiles[]`; per-profile SVG preview.
- Acceptance: `scripts/acceptance_phase13.py` → `PHASE_13_ACCEPTANCE_OK`.
- Verified: two bodies 59214.601837 / 7717.256661 mm³; 248 tests.
- Report: `docs/PHASE_13_REPORT.md`.

### Phase 14 — per-profile extrusion heights
- `drawing_import(heights=[h1,h2,...])` aligned with selected profiles.
- `DXF_HEIGHTS_MISMATCH` on count mismatch; each value validated `(0,100000] mm`.
- Acceptance extends Phase 13 script: `PHASE_14_HEIGHTS_OK`; second body at 5 mm,
  volume 3858.628330 mm³.
- Report: `docs/PHASE_14_REPORT.md`.

### Phase 15 — SVG vector import
- `drawing_analyze` / `drawing_import` auto-detect `.svg`; `svgelements` 96 dpi → mm.
- Closed SVG paths → Profile/multi-Body; open paths ignored; Bezier tessellated.
- Acceptance: `scripts/acceptance_phase15.py` → `PHASE_15_ACCEPTANCE_OK`.
- Verified: 100×60×10 SVG plate + Ø10 hole, volume 59214.601837 mm³; 252 tests.
- PDF explicitly returns `PDF_IMPORT_NOT_IMPLEMENTED` (Phase 16 target).
- Report: `docs/PHASE_15_REPORT.md`.

### Phase 16 — PDF vector import
- `drawing_analyze` / `drawing_import` auto-detect `.pdf`; PyMuPDF drawings → Segment/Loop.
- PDF points → mm, y flip; page=1-based; min_area filter; scanned page rejected.
- Acceptance: `scripts/acceptance_phase16.py` → `PHASE_16_ACCEPTANCE_OK`.
- Verified: 100×60×10 vector PDF + Ø10 hole, volume 59214.601837 mm³; 255 tests.
- Report: `docs/PHASE_16_REPORT.md`.

### Phase 17 — PDF/SVG noise filters
- PDF `color`/`min_width`/`max_width`; SVG `layer` by path id; min_area already in PDF.
- Structured errors `PDF_NO_MATCHING_GEOMETRY` / `SVG_LAYER_NOT_FOUND`.
- Acceptance: Phase 16 PDF acceptance still passes; 257 tests.
- Report: `docs/PHASE_17_REPORT.md`.

### Phase 18 — PDF clip region
- `clip=[xmin,ymin,xmax,ymax]` mm; only fully-contained drawings.
- `PDF_NO_CLIP_GEOMETRY` / `PDF_CLIP_INVALID`; warnings PDF_CLIPPED/FILTERED.
- Test: two-part PDF, clip selects one; 261 tests.

### Phase 19 — raster silhouette
- PNG/JPG/BMP/TIFF/WEBP + required `pixels_per_mm`.
- OpenCV `RETR_CCOMP` + approxPolyDP → Segment/Loop/Profile; holes/multi-profile.
- `threshold`, `invert`, `min_area`; line-art/OCR explicitly unsupported.
- Acceptance: `scripts/acceptance_phase19.py` → `PHASE_19_ACCEPTANCE_OK`; 10×6×10 mm, ~561.8 mm³.
- Report: `docs/PHASE_18_REPORT.md` / `docs/PHASE_19_REPORT.md`.

### Phase 20 — raster line-art mode
- `mode="line"`: morphology close + RETR_TREE + even-depth stroke boundaries.
- Nested strokes (outer frame + circular hole) become Profile/Hole.
- No OCR / dimension recognition; pixels_per_mm still required.
- Tests: white-background 2px frame + 2px circle → 10×6 mm, 1 hole.
- Acceptance: `scripts/acceptance_phase20.py` → `PHASE_20_ACCEPTANCE_OK`.
- Report: `docs/PHASE_20_REPORT.md`; 262 tests.

### Phase 21 — broken line-art repair
- `gap_close` (0..50 px) morphology closing in image line mode; default 1.
- Repairs 12 px gap in 2 px stroke frame while keeping circular hole.
- Warning/error: `IMAGE_GAP_CLOSE_INVALID`; larger values may fill small holes.
- Acceptance: `scripts/acceptance_phase21.py` → `PHASE_21_ACCEPTANCE_OK`; 263 tests.
- Report: `docs/PHASE_21_REPORT.md`.

### Final audit — v0.2.0
- `scripts/acceptance_all.ps1` → `ALL_ACCEPTANCE_OK` (Phase 1/2/3/3.5/4/6/7/8/9/10)
- `pytest` 232 passed; wheel/sdist verification `RELEASE_VERIFY_OK 0.2.0`
- Report: `docs/FINAL_AUDIT.md`

## 4. Decisions / limitations

- Declarative Schema → compiler → bridge payload is the only main path; no arbitrary script execution.
- Public assembly/drawing inputs never expose raw Face/Edge indices.
- `model_create` creates one PartDesign Body per call; multi-body reuse is future work.
- `model_modify` rebuilds child features on the same Body; it preserves Name/Placement but is not
  transactional if the FreeCAD build stage fails.
- `revolved` accepts one revolve; `lofted` uses one same-plane loft with offset sections; boolean supports
  ordered chains but results are `Part::*` features, not PartDesign Bodies, so they cannot be `model_modify` targets.
- Native Assembly supports fixed/plane_coincident with offset=0; axial/distance native are not implemented.
- TechDraw headless cannot project model edges; DXF alone is not a complete drawing.
- PDF/SVG export uses `TechDrawGui` in GUI mode; headless returns `GUI_REQUIRED`.

## 5. Next actions

1. v0.4.0 released; Phase 13–21 are on main.
2. Phase 22: OCR dimension calibration, adaptive gap close / hole protection, PDF multi-page.
3. Multi-view reconstruction research; v0.4.0 release after validation.
