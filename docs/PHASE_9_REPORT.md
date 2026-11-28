# Phase 9 Report — lofted、多孔与链式 boolean

## 1. 结论

Phase 9 完成：FeatureSpec 现在支持 **lofted** 过渡体、**多孔** pocket 与 **链式 boolean**
（fuse/common/cut 顺序组合，结果可命名并被后续操作引用）。多孔参数修改会同步 pocket sketch 内全部
circle，而不是只改第一个。

- 测试：`python -m pytest` → **227 passed**
- Phase 9 验收：`scripts/acceptance_phase9.py` → `PHASE_9_ACCEPTANCE_OK`
- Phase 8 回归：`PHASE_8_USABILITY_OK`
- Phase 3.5/7 验收保持通过

## 2. Schema / 编译

### 2.1 lofted

- sketch 新增 `offset`：沿平面法向（XY→Z、XZ→Y、YZ→X）偏移，用于不同截面。
- `loft` 操作：`profile` + `sections[]` + 可选 `ruled/closed/midplane`。
- 编译器要求：同一 plane、offset 互不相同；`closed=true` 至少 3 个截面。
- 错误：`LOFT_PLANES_MISMATCH`、`LOFT_DEGENERATE_SECTIONS`、`LOFT_OPERATION_MISMATCH`、
  `LOFT_SECTIONS_INVALID`。

### 2.2 多孔

- 一个 sketch 可包含多个 circle；`pocket` 一次切出多孔。
- `model_modify` 的 `hole_diameter`/`hole_radius` 遍历所有 pocket sketch 的所有 circle，更新
  半径与 diameter/radius 约束；显式 sketch patch 优先。
- 示例：`examples/specs/plate_two_holes.json`。

### 2.3 链式 boolean

- boolean operations 可多个；每个操作可带 `name` 作为结果对象名。
- 后续操作可引用前面的结果；引用未来结果返回 `BOOLEAN_FORWARD_REFERENCE`。
- 结果名唯一；bridge 顺序创建 Part::MultiFuse/MultiCommon/Cut，最终对象是最后一个操作。
- 仍不支持 boolean 结果的 `model_modify`/`reuse`。

## 3. 验收证据

`acceptance_phase9.py`（真实 MCP stdio + headless FreeCAD）：

| 检查 | 结果 |
|---|---|
| loft bottom 20×20 → top 40×40，offset 0→20 | volume 18666.666667，bbox z [0,20] |
| 双孔板 100×60×12，两孔 Ø8.5 | volume 70638.119585，faces=8 |
| `model_modify` 两孔 → Ø10 | volume 70115.044408；two_holes 两个 radius 均为 5.0 |
| chained `fuse(A,B) -> cut(C)` | 对象 `final`（Part::Cut），features `["merged","final"]`，volume 7875 |
| 混合 plane loft | `LOFT_PLANES_MISMATCH` |
| 前向 boolean 引用 | `BOOLEAN_FORWARD_REFERENCE` |

## 4. 已知限制

- Loft 只支持同一 sketch plane + 法向 offset；不支持任意空间截面/引导线。
- Loft 只允许一个 operations（profile + sections）；loft 后 fillet/chamfer 未启用。
- 链式 boolean 只支持顺序引用前面的结果；环状引用、boolean 结果再 modify 不支持。
- 多孔参数同步按 pocket sketch 全量更新；若同一 sketch 同时含不同直径孔，需要显式 sketch patch。
- `model_modify` 仍只重建 PartDesign Body，不适用于 Part::* boolean 结果。

## 5. 下一步

1. 发布工程：wheel/sdist、CI 矩阵、版本化。
2. 出图深度：孔径/半径/链式尺寸、多图纸。
3. Loft 引导线/多 profile pad、boolean 环状组合。
