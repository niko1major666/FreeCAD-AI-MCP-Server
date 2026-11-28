# Project Progress / Session State

## 1. Current state

- Phase 1–6 complete.
- Tests: `python -m pytest` → **197 passed**.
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
| 4A | `270d600` | `46156477795` success |
| 4B/4C | `117550f` | `46156936049` success |
| 5 | `e5acb88` | `46157296788` success |
| 6 | `b7602da` | `46157916372` success |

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
- Native joints remain deferred; `backend="native"` is rejected.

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

## 4. Decisions / limitations

- Declarative Schema → compiler → bridge payload is the only main path; no arbitrary script execution.
- Public assembly/drawing inputs never expose raw Face/Edge indices.
- `model_create` creates one PartDesign Body per call; multi-body reuse is future work.
- `model_modify` rebuilds child features on the same Body; it preserves Name/Placement but is not
  transactional if the FreeCAD build stage fails.
- Native Assembly solver is inert in the probe; only enable after a movement assertion.
- TechDraw headless cannot project model edges; DXF alone is not a complete drawing.
- PDF/SVG export uses `TechDrawGui` in GUI mode; headless returns `GUI_REQUIRED`.

## 5. Next actions

1. Optional Phase 3.5 native Assembly spike (key product fork).
2. Expand modeling types (revolved/lofted/boolean) and multi-profile/multi-hole patches.
3. Richer dimensioning (hole diameter/radius, explicit dimension list) and multi-sheet drawings.
4. Release engineering: wheel/sdist and CI matrix.
