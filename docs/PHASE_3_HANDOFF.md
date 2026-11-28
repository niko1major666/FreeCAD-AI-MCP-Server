# Phase 3 Handoff — after 3A

## 1. State

- Phase 2: `f5c4f11`, CI `46151048374` success.
- Phase 3 probe/plan: `a33799a`; decision **placement-first** (provisional; native deferred to 3.5).
- Phase 3A: commit **`9642e6b`** (AssemblySpec + placement compiler); **142 tests pass**.
- Push status at handoff: `main` is **ahead 1**; GitHub 443 was unreachable, a background retry was running.
- Main session context: **~727k tok, COMPRESS**; stop here and continue 3B in a fresh session.
- Working tree: clean except the handoff/taskbook commit.

## 2. Verify / recover

```powershell
cd D:\cline桌面端\FreeCAD-AI-MCP-Server
git status -sb
git push --porcelain origin main
.\.venv\Scripts\python.exe -m pytest -q
```

Expected: 142 passed; origin has `9642e6b` (or the handoff commit). If push still fails, keep the commit local and retry.

## 3. Phase 3A artifacts

- Schema: `docs/schemas/assembly_spec.{md,json}`; packaged copies in `resources_data/`
- Compiler: `src/freecad_ai_mcp/compiler/assembly_{schema,selectors,placement,plan}.py`
- Tests: `tests/test_assembly_{schema,selectors,plan}.py`
- Compiler contract: `compile_assembly(spec, geometry=...)` / `compile_assembly_payload`; geometry injection keys `{part_id: {port: {origin, z, x, subelement}}}`.
- Risks: backend=auto resolves to placement + warning; native not implemented; axial/distance return partial warnings; plane/fixed share rigid contact semantics; schema `oneOf` errors are flattened.

## 4. Next: 3B (placement-first)

Taskbook: `docs/taskbooks/phase3b.md`. Read `docs/PHASE_3_PLAN.md` §5-7 and the 3A compiler before coding.

Scope:
- `bridge/FreeCADMCPBridge/assembly.py`: `assembly.geometry/create/add_joint/solve/inspect/list`, placement only.
- Geometry port inspection: topmost/bottommost planar face, mount_face, hole_axis; emit the exact 3A injection contract; no raw topology in public inputs.
- MCP tools: `assembly_create`, `assembly_add_joint`, `assembly_solve`, `assembly_inspect`, `assembly_list`; register in tools/server.
- Update tool-count tests and `scripts/acceptance_phase2.py` to a subset assertion (Phase 3 adds tools).
- Update bridge contract + packaged copy + README.
- No native joints, no GUI, no commit/push. Run pytest; 3C does the real FreeCAD acceptance.

## 5. Then: 3C

- `scripts/acceptance_phase3.py`: real MCP stdio + headless FreeCAD; two parts, fixed/plane mate, placement verify, invalid selector; fallback warning.
- `docs/PHASE_3_REPORT.md`; CI.
- Optional native spike (3.5): selection-path refs / `setJointConnectors` / vertex-qualified subelements; only enable native after a movement assertion.

## 6. Notes

- The user was asked native-vs-fallback; the question timed out, so placement-first is provisional and reversible.
- Qwen Phase 3A review was not run (design call at xhigh timed out earlier); a compact review can be added if needed.
