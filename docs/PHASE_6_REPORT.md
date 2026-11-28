# Phase 6 Report — model_modify 与 PartDesign Body 复用

## 1. 结论

Phase 6 完成：`model_modify` 可以从 Body 上保存的 FeatureSpec 出发，合并参数/草图/操作 patch，
在**同一个 PartDesign Body** 上移除旧子特征并重建，因此 Body Name/Placement 保持稳定，装配与
TechDraw 对 Body 的引用继续有效。`model_create(reuse=true)` 提供整体 spec 替换但保留 Body 的路径。

- 测试：`python -m pytest` → **197 passed**
- Phase 6 验收：`scripts/acceptance_phase6.py` → `PHASE_6_ACCEPTANCE_OK`
- Phase 5 回归：CI `46157296788` success；Phase 4/3 验收保持通过

## 2. 工具与 patch 契约

`model_modify(object, patch, document?, dry_run?)`：

| patch 字段 | 行为 |
|---|---|
| `parameters` | 合并数值；`length/width` 同步第一个矩形轮廓，`height` 同步第一个 pad，`hole_diameter/hole_radius` 同步第一个 pocket 圆与直径/半径约束 |
| `sketches` | `{name: partial}` 合并，或 full list 按 name 替换/新增 |
| `operations` | 替换整个 operations 数组（schema/feasibility 仍会校验） |
| `output` | 更新输出名 |
| `base_plane` | 更新基平面 |
| `name` | 禁止（`PATCH_NAME_IMMUTABLE`）；Body 标识保持不变 |

`model_create(..., reuse=true)`：若同名 `PartDesign::Body` 存在，则重建其子特征；否则创建新 Body
并附 `REUSE_TARGET_MISSING` 警告（不静默改变目标）。

Body 上保存 `MCPFeatureSpec` 字符串属性；`model_inspect` 暴露 `feature_spec` 供 Agent 读取/修改。
`MCP*` 元数据不会出现在 `model_list` 的公共 `parameters` 中。

## 3. 验收证据

`acceptance_phase6.py` 使用真实 MCP stdio + headless FreeCAD：

| 步骤 | 断言 |
|---|---|
| `model_create` plate 100×60×12 + Ø8.5 孔 | volume 71319.06、bbox z [0,12] |
| `model_modify` `{height:20, hole_diameter:12}` | Body 仍为 `plate`、`reused=true`、volume 117738.05、bbox z [0,20] |
| `model_inspect` | `feature_spec.parameters.height=20`、hole radius=6 |
| `model_create` plate height 25, `reuse=true` | Body 仍为 `plate`（非 `plate001`）、volume 147172.57、bbox z [0,25] |
| 新建 riser | 第二个 Body `riser` 与 plate 并存 |
| `model_list` | bodies 同时包含 `plate` 与 `riser` |
| `model_modify` riser height 40 | riser bbox z [0,40]，plate 仍 z [0,25] |
| 负路径 | `ghost` → NOT_FOUND；`patch.name` → PATCH_NAME_IMMUTABLE；`hole_diameter=-1` → PATCH_INVALID |

## 4. 已知限制

- 重建不是事务性的：bridge 先移除旧子特征，再创建新特征；若 FreeCAD 构建阶段失败，旧特征可能已
  被移除。MCP 编译器已先完成 schema/feasibility 校验，但无法完全消除该风险。
- 参数同步只针对第一个矩形轮廓、第一个 pad、第一个 pocket 圆；多轮廓/多孔/多 pad 需使用显式
  `sketches`/`operations` patch。
- 不保留 PartDesign 历史编辑链；每次 modify 是“删除子特征 + 重建”，Body Name/Placement 稳定。
- `model_modify` 不自动重算装配 placement 或更新既有 TechDraw 页面；返回的 next_actions 建议
  `assembly_solve` / `drawing_create`，需要 Agent 显式调用。
- 仅支持 `type=prismatic`；revolved/lofted/boolean 仍返回 `UNSUPPORTED_TYPE`。

## 5. 下一步

1. 可选 Phase 3.5 原生 Assembly joint spike。
2. 扩展 FeatureSpec：revolved/lofted/boolean/多 Body 布尔组合。
3. `model_modify` 增强：多 profile/多孔参数同步、特征级增删、事务性重建。
4. 出图增强：孔径/半径/链式尺寸、显式尺寸列表、多图纸。
