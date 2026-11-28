# Phase 7 Report — revolved 与 boolean FeatureSpec

## 1. 结论

Phase 7 完成：`FeatureSpec` 从单一 prismatic 扩展到 **revolved**（PartDesign Revolution）与
**boolean**（Part fuse/common/cut）。自然语言可描述轴套/旋转体与零件布尔组合；编译器在调用
bridge 前完成 Schema、操作类型、轴/角度、源引用与 profile 跨轴校验。

- 测试：`python -m pytest` → **209 passed**
- Phase 7 验收：`scripts/acceptance_phase7.py` → `PHASE_7_ACCEPTANCE_OK`
- Phase 6 回归：`PHASE_6_ACCEPTANCE_OK`；Phase 2/3 验收保持通过

## 2. Schema / 编译契约

### revolved

```json
{
  "name": "bushing",
  "type": "revolved",
  "parameters": {"length": 20, "outer_diameter": 24, "inner_diameter": 16},
  "base_plane": "XY",
  "sketches": [
    {"name": "profile", "plane": "XY",
     "geometry": [{"kind": "rectangle", "center": [10, 0], "width": 4, "height": 20}]}
  ],
  "operations": [
    {"op": "revolve", "sketch": "sketch:profile", "angle": 360, "axis": "V_Axis"}
  ],
  "output": "bushing"
}
```

- `axis`：`V_Axis` / `H_Axis` / `N_Axis`（sketch 轴）；默认 `V_Axis`。
- `angle` ∈ (0, 360]；`midplane` / `reversed` 可选。
- 编译器拒绝跨越回转轴的 profile：`REVOLVE_PROFILE_CROSSES_AXIS`。
- bridge 创建 `Sketcher::SketchObject` + `PartDesign::Revolution`，`ReferenceAxis` 指向 sketch 轴。

### boolean

```json
{
  "name": "fused_blocks",
  "type": "boolean",
  "parameters": {},
  "operations": [{"op": "fuse", "objects": ["block_a", "block_b"]}],
  "output": "fused_blocks"
}
```

- `fuse` / `common`：`objects` ≥ 2；`cut`：`base` + `tools[]`（≥1，base 不能是 tool）。
- bridge 产物：`Part::MultiFuse` / `Part::MultiCommon` / `Part::Cut`。
- boolean 结果不是 PartDesign Body，`model_modify` 不适用；`reuse=true` 拒绝（`UNSUPPORTED`）。

## 3. 验收证据

`acceptance_phase7.py`（真实 MCP stdio + headless FreeCAD）：

| 检查 | 结果 |
|---|---|
| block_a 20³ / block_b 10³ | volumes 8000 / 1000 |
| boolean fuse | `Part::MultiFuse`，volume 8000 |
| boolean common | `Part::MultiCommon`，volume 1000 |
| boolean cut | `Part::Cut`，volume 7000 |
| revolved bushing | `PartDesign::Body` + Revolution，volume 5026.548246（π×(12²−8²)×20） |
| `model_inspect` bushing | `feature_spec.type="revolved"`、axis `V_Axis` |
| `model_list` | 包含 fused/common_result/cut_result/bushing |
| unknown boolean source | bridge `NOT_FOUND`（-32001） |
| profile 跨轴 | `REVOLVE_PROFILE_CROSSES_AXIS`，未调用 bridge |

## 4. 已知限制

- `revolved` 只接受一个 revolve 操作；不支持 revolve 后再 fillet/chamfer（schema 可表达，但
  compiler 只允许单一 revolve）。
- `boolean` 只接受一个布尔操作；多步布尔需分多个对象链式调用。
- boolean 源必须是已有有效 shape；结果不保留参数化历史，不能 `model_modify`。
- `N_Axis` 回转几何可能自交；编译器仅给 `REVOLVE_NORMAL_AXIS` 警告，最终以 B-Rep 校验为准。
- profile 跨轴检查基于矩形/圆的包围范围；复杂自交 profile 仍由 FreeCAD B-Rep 校验拦截。
- 仍只支持 `prismatic/revolved/boolean`；lofted 返回 `UNSUPPORTED_TYPE`。

## 5. 下一步

1. 可选 Phase 3.5 原生 Assembly joint spike。
2. lofted / multi-profile / multi-hole 与特征级布尔组合。
3. 出图增强：孔径/半径/链式尺寸、显式尺寸列表、多图纸。
4. 发布工程：wheel/sdist、CI 矩阵、安装器。
