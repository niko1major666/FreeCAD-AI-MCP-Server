# FeatureSpec — 声明式特征建模 Schema

> 状态：Phase 1 发布 Schema 与文档；编译器在 Phase 2 实现。
> MCP Resource：`schema://feature`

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
  "operations": [
    {"op": "pad", "sketch": "sketch:base_profile", "length": 12},
    {"op": "pocket", "sketch": "sketch:center_hole", "depth": 12, "through_all": true}
  ],
  "output": "mounting_plate"
}
```

Phase 1 只发布该 Schema，不执行上述编译；Phase 2 的验收将以这个示例为基准。
