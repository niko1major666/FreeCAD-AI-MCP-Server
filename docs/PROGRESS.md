# Project Progress / Session State

## 1. Current state

- Phase: **2 complete**; commit `f5c4f11`; CI run `46151048374` success.
- Phase 3: probe/plan `a33799a`; **placement-first** provisional; 3A (AssemblySpec + compiler) next.
- Phase 1 commit: `aaa0400`; Phase 2 supersedes it on `main`.
- Verification: `pytest -q` → 72 passed; `scripts/acceptance_phase2.py` → `PHASE_2_ACCEPTANCE_OK`.
- Phase 1 acceptance was adjusted to a subset assertion so the 4 Phase 1 tools coexist with the 3 Phase 2 tools.
- Repo: `D:\cline桌面端\FreeCAD-AI-MCP-Server`; branch `main`.
- Main session model (measured): `deepseek-flash`; Qwen4-Max/xhigh is configured but the running Cline session still needs a model switch/restart.
- Context measurement: `COMPRESS` (~624k tok before Phase 2); main window must stay summary-only.

## 2. Phase 2 evidence

- Report: `docs/PHASE_2_REPORT.md` (commit/CI recorded in §4)
- Schema: `docs/schemas/feature_spec.json`, `docs/schemas/feature_spec.md`
- Compiler: `src/freecad_ai_mcp/compiler/{schema,selectors,feasibility,plan}.py`
- Tools: `src/freecad_ai_mcp/tools/model_tools.py` (`model_create`, `model_inspect`, `model_list`)
- Bridge: `bridge/FreeCADMCPBridge/model.py` (`model.create`, `model.inspect`, `model.list`)
- Acceptance: `scripts/acceptance_phase2.py` → `PHASE_2_ACCEPTANCE_OK`
- Tests: `tests/test_feature_schema.py`, `tests/test_selectors.py`, `tests/test_model_tools.py`
- Measured part: 100×60×12 plate + Ø8.5 through hole; faces=7, edges=15, vertices=10, volume=71319.059792.
- CI: https://github.com/niko1major666/FreeCAD-AI-MCP-Server/actions/runs/46151048374

## 2.1 Phase 3 probe evidence

- Plan: `docs/PHASE_3_PLAN.md` (API, placement fallback, selectors, decision rule, tests, forks)
- Raw probe: `docs/phase3_probe.log`; script: `scripts/dev/phase3_probe.py`
- Commit: `a33799a`
- Finding: native `JointGroup`/`App::FeaturePython` joints construct, but headless `solve()` returns 0 with no placement change; direct Placement works.
- Provisional decision: placement-first; native deferred to 3.5 behind a movement assertion.

## 3. Phase 2 decisions

- FeatureSpec has a `sketches` array (name/plane/geometry/constraints) so `sketch:<name>` resolves without raw topology.
- Compiler validates Schema → selectors → feasibility before producing the bridge payload.
- Bridge executes only the compiled payload; raw Face/Edge indices are not public input.
- `model_create` creates one PartDesign Body per call; multi-body/reuse is Phase 3 work.
- Fillet/chamfer selectors `all_vertical_edges` / `all_vertical_edges_of_hole`; a 0-edge match now returns `OPERATION_FAILED` with alternatives.
- `model_modify` is not in Phase 2; deferred.

## 4. Context governance notes

- The Phase 2 sub-agent task book budget was 40 tools / 12 iterations / 120k tokens / 30 min; actual usage was ~49 iterations and ~4.8M input tokens. The task was too coarse.
- Future waves: split into smaller task books (selector/compiler / bridge builder / tools+tests), cap at ~20 tools, and require diff summaries instead of full-file reads.
- Main window keeps only phase progress, decisions, and evidence pointers; full logs stay in files.
- The Qwen Phase 2 design call at xhigh exceeded the practical wait window and was stopped; it did not block implementation. A compact Qwen review can be run on the Phase 2 summary if needed.

## 5. Next actions

1. Phase 2 is committed/pushed (`f5c4f11`) and CI is green (`46151048374`).
2. Phase 3 probe/plan is committed/pushed (`a33799a`); decision is **placement-first** (provisional, reversible).
3. 3A: AssemblySpec schema + placement compiler/selectors + unit tests (no FreeCAD).
4. 3B: bridge `assembly.*` handlers + MCP tools + tests.
5. 3C: real MCP stdio acceptance + Phase 3 report; native spike deferred to 3.5.
6. Add the deferred single-flight/concurrency test before Phase 3 writes.
