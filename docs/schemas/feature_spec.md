# FeatureSpec — 声明式特征建模 Schema

> 状态：**Phase 2 已实现**（prismatic 编译器 + `model_create` / `model_inspect` / `model_list`）；
> **Phase 12** 增加 DXF 导入所需的 `line` / `arc` 闭合轮廓几何。
> 机器可读 schema：`docs/schemas/feature_spec.json`（打包副本 `resources_data/feature_spec.json`）。
> MCP Resource：`schema://feature`
>
> Phase 2 在 Phase 1 schema 上新增 `sketches` 数组（`name` / `plane` / `geometry` / `constraints`），
> 使 `operations[].sketch` 可以通过 `sketch:<name>` 解析到具体草图。下面 §2 保留基础字段的说明，
> 完整定义以 `docs/schemas/feature_spec.json` 为准。

## 1. 目标

`FeatureSpec` 是“一个零件的声明式定义”。LLM 只描述几何意图、参数和语义选择器；编译器负责把它转换为 FreeCAD 的 `Part::Feature` / PartDesign 对象图，并在执行前完成 Schema 校验、选择器解析和几何可行性检查。

## 2. JSON Schema

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "schema://feature",
  "title": "FeatureSpec",
  "type": "object",
  "required": ["name", "type", "parameters", "operations"],
  "additionalProperties": false,
  "properties": {
    "name": {"type": "string", "minLength": 1, "description": "零件名，ASCII 安全标识符"},
    "type": {
      "type": "string",
      "enum": ["prismatic", "revolved", "lofted", "boolean", "fillet", "chamfer"]
    },
    "parameters": {
      "type": "object",
      "description": "类型相关参数；prismatic 至少包含 length/width/height",
      "additionalProperties": {"type": "number"}
    },
    "base_plane": {
      "oneOf": [
        {"type": "string", "enum": ["XY", "XZ", "YZ"]},
        {
          "type": "object",
          "required": ["origin", "normal"],
          "properties": {
            "origin": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
            "normal": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3}
          },
          "additionalProperties": false
        }
      ]
    },
    "operations": {
      "type": "array",
      "minItems": 1,
      "items": {"$ref": "#/$defs/operation"}
    },
    "output": {"type": "string", "description": "PartObjectRef；省略时使用 name"}
  },
  "$defs": {
    "operation": {
      "oneOf": [
        {
          "type": "object",
          "required": ["op", "sketch", "length"],
          "additionalProperties": false,
          "properties": {
            "op": {"const": "pad"},
            "sketch": {"type": "string"},
            "length": {"type": "number", "exclusiveMinimum": 0},
            "symmetric": {"type": "boolean", "default": false},
            "reverse": {"type": "boolean", "default": false}
          }
        },
        {
          "type": "object",
          "required": ["op", "sketch", "depth"],
          "additionalProperties": false,
          "properties": {
            "op": {"const": "pocket"},
            "sketch": {"type": "string"},
            "depth": {"type": "number", "exclusiveMinimum": 0},
            "through_all": {"type": "boolean", "default": false}
          }
        },
        {
          "type": "object",
          "required": ["op", "edges", "radius"],
          "additionalProperties": false,
          "properties": {
            "op": {"const": "fillet"},
            "edges": {"type": "string"},
            "radius": {"type": "number", "exclusiveMinimum": 0}
          }
        },
        {
          "type": "object",
          "required": ["op", "edges", "size"],
          "additionalProperties": false,
          "properties": {
            "op": {"const": "chamfer"},
            "edges": {"type": "string"},
            "size": {"type": "number", "exclusiveMinimum": 0}
          }
        }
      ]
    }
  }
}
```

## 3. 语义选择器（唯一对外契约）

禁止把 `Face6`、`Edge12`、`Vertex5` 等裸拓扑索引作为 LLM 输入。选择器必须是可解析的语义字符串：

| 选择器 | 含义 |
|---|---|
| `topmost_planar_face` | 当前形状中法向 +Z、面积最大的平面 |
| `bottom_planar_face` | 当前形状中法向 -Z 的平面 |
| `all_vertical_edges_of_hole` | 所有孔特征产生的竖直边 |
| `hole:mount_hole:inner_cylindrical` | 名为 `mount_hole` 的孔的内圆柱面 |
| `sketch:base_profile` | 名为 `base_profile` 的草图 |
| `face:normal=+Z,largest` | 法向 +Z 的最大平面（通用规则形式） |

Phase 2 的编译器负责把选择器解析为当前拓扑上的实际对象；解析失败时必须返回结构化错误和可选替代选择器，而不是回退到裸索引。

## 4. 校验与错误

执行顺序：

1. JSON Schema 校验；
2. 选择器语法与存在性解析；
3. 几何可行性检查（例如 fillet 半径小于相邻边长度、pocket 深度大于板厚时给出警告/错误）；
4. 编译为 FreeCAD 对象图；
5. `recompute` 后检查 `Shape.isValid()`；
6. 返回结构化状态。

结构化错误示例：

```json
{
  "ok": false,
  "error": {
    "code": "SELECTOR_NOT_FOUND",
    "message": "Selector 'hole:mount_hole:inner_cylindrical' did not match any face.",
    "hint": "Create the mount_hole pocket before referencing it, or use 'all_vertical_edges_of_hole'.",
    "available_selectors": ["topmost_planar_face", "bottom_planar_face"]
  }
}
```

## 5. 示例：100×60×12 的板，中心 Ø8.5 通孔

```json
{
  "name": "mounting_plate",
  "type": "prismatic",
  "parameters": {"length": 100, "width": 60, "height": 12},
  "base_plane": "XY",
  "sketches": [
    {
      "name": "base_profile",
      "plane": "XY",
      "geometry": [{"kind": "rectangle", "center": [0, 0], "width": 100, "height": 60}]
    },
    {
      "name": "center_hole",
      "plane": "XY",
      "geometry": [{"kind": "circle", "center": [0, 0], "radius": 4.25}],
      "constraints": [{"kind": "diameter", "geometry": 0, "value": 8.5}]
    }
  ],
  "operations": [
    {"op": "pad", "sketch": "sketch:base_profile", "length": 12},
    {"op": "pocket", "sketch": "sketch:center_hole", "depth": 12, "through_all": true}
  ],
  "output": "mounting_plate"

## 7. Phase 7 扩展：revolved 与 boolean

### 7.1 revolved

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

- `axis` 是 sketch 轴：`V_Axis` / `H_Axis` / `N_Axis`；默认 `V_Axis`。
- `angle` ∈ (0, 360]；`midplane` / `reversed` 可选。
- profile 必须完全位于回转轴一侧；跨越轴返回 `REVOLVE_PROFILE_CROSSES_AXIS`。
- 编译产物在 PartDesign Body 中创建 Sketch + PartDesign::Revolution。

### 7.2 boolean

```json
{
  "name": "fused_blocks",
  "type": "boolean",
  "parameters": {},
  "operations": [{"op": "fuse", "objects": ["block_a", "block_b"]}],
  "output": "fused_blocks"
}
```

## 8. Phase 9 扩展：lofted、多孔与链式 boolean

### 8.1 lofted

```json
{
  "name": "transition",
  "type": "lofted",
  "parameters": {},
  "base_plane": "XY",
  "sketches": [
    {"name": "bottom", "plane": "XY", "offset": 0,
     "geometry": [{"kind": "rectangle", "center": [0, 0], "width": 20, "height": 20}]},
    {"name": "top", "plane": "XY", "offset": 20,
     "geometry": [{"kind": "rectangle", "center": [0, 0], "width": 40, "height": 40}]}
  ],
  "operations": [{"op": "loft", "profile": "sketch:bottom", "sections": ["sketch:top"]}],
  "output": "transition"
}
```

- `sketch.offset` 沿平面法向偏移（XY→Z、XZ→Y、YZ→X）；Sections 必须有不同 offset。
- 所有 loft sketches 必须使用同一 plane；否则 `LOFT_PLANES_MISMATCH`。
- `loft` 只需一个 profile + ≥1 sections；`closed=true` 需要 ≥3 个截面。
- bridge 创建 `PartDesign::AdditiveLoft`（Profile + Sections），产物是 PartDesign Body。

### 8.2 多孔

一个 sketch 可以包含多个 circle，`pocket` 一次切出多个孔；`model_modify` 的
`hole_diameter`/`hole_radius` 会更新所有 pocket sketch 中的所有 circle（显式 sketch patch 优先）。
示例：`examples/specs/plate_two_holes.json`。

### 8.3 链式 boolean

```json
{
  "name": "chained_result",
  "type": "boolean",
  "parameters": {},
  "operations": [
    {"op": "fuse", "name": "merged", "objects": ["block_a", "block_b"]},
    {"op": "cut", "name": "final", "base": "merged", "tools": ["block_c"]}
  ],
  "output": "final"
}
```

- `name` 是中间/最终结果对象名；后续操作可引用前面的结果。
- 结果名必须唯一且不能引用未来结果（`BOOLEAN_FORWARD_REFERENCE`）。
- 最终对象是最后一个操作的结果；boolean 结果不是 PartDesign Body，不能 `model_modify`。


- `fuse` / `common`：`objects` ≥ 2，引用已存在文档对象 Name/Label。
- `cut`：`base` + `tools[]`（≥1）；base 不能同时是 tool。
- 编译产物是 `Part::MultiFuse` / `Part::MultiCommon` / `Part::Cut`，不是 PartDesign Body；
  `model_modify` 只支持 Body，boolean 结果不可 patch。
- `model_create(reuse=true)` 不支持 boolean。
- 错误码：`BOOLEAN_SOURCES_INVALID`、`BOOLEAN_OPERATION_MISMATCH`、`TYPE_OPERATION_MISMATCH`。

}
```

该示例是 Phase 2 验收基准（`scripts/acceptance_phase2.py`）：结果应为一个有效实体，
bbox = 100 × 60 × 12 mm，体积 ≈ 71319 mm³（= 72000 − π·4.25²·12）。

## 6. Phase 2 编译支持矩阵

| 项 | Phase 2 行为 |
|---|---|
| `type` | 只编译 `prismatic`；其他类型 schema 合法但返回 `UNSUPPORTED_TYPE` |
| `base_plane` | 只接受 `"XY"` / `"XZ"` / `"YZ"`；`{origin, normal}` 返回 `UNSUPPORTED_PLANE` |
| `sketch.geometry` | `circle`（center/radius）、`rectangle`（center/width/height）、`line`（start/end）与 `arc`（start/mid/end）；`loop` id 把同一 sketch 中的多个闭合线框分开 |
| `sketch.constraints` | `diameter`/`radius`/`width`/`height` 作为**校验**约束（必须与几何一致，否则 `CONSTRAINT_MISMATCH`）；`horizontal`/`vertical`/`coincident`/`equal`/`distance_*` 目前仅作声明，不驱动求解器 |
| `operations` | 第一个操作必须是 `pad`；`pocket` 支持 `through_all`；`fillet`/`chamfer` 只接受边选择器 |
| 边选择器 | `all_vertical_edges`、`all_vertical_edges_of_hole`（其余返回 `SELECTOR_WRONG_TYPE`） |
| 可行性错误码 | `BASE_OPERATION`、`POCKET_TOO_DEEP`、`HOLE_OUTSIDE_PROFILE`、`HOLE_SPANS_PROFILE`、`WIRE_NOT_CLOSED`、`FILLET_TOO_LARGE`、`CHAMFER_TOO_LARGE`、`CONSTRAINT_MISMATCH` |

Bridge 端的 `model.create` 只执行编译器产出的 payload（`sketches` + `operations` + `parameters`），
不再接受裸拓扑索引；`model.inspect` 返回的 `selectors` 字段列出当前零件可继续使用的语义选择器。
