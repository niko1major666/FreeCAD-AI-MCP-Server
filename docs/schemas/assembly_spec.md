# AssemblySpec — 声明式装配 Schema

> 状态：Phase 1 发布 Schema 与文档；编译器在 Phase 3 实现。
> MCP Resource：`schema://assembly`

## 1. 目标

LLM 不输出 placement 矩阵，只声明“哪个零件与哪个零件以什么关系连接”。编译器负责求解并设置 placement。

## 2. JSON Schema

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "schema://assembly",
  "title": "AssemblySpec",
  "type": "object",
  "required": ["name", "parts", "mates"],
  "additionalProperties": false,
  "properties": {
    "name": {"type": "string", "minLength": 1},
    "parts": {
      "type": "array",
      "minItems": 1,
      "items": {
        "type": "object",
        "required": ["ref"],
        "additionalProperties": false,
        "properties": {
          "ref": {"type": "string"},
          "grounded": {"type": "boolean", "default": false}
        }
      }
    },
    "mates": {
      "type": "array",
      "items": {
        "oneOf": [
          {
            "type": "object",
            "required": ["type", "a", "b"],
            "additionalProperties": false,
            "properties": {
              "type": {"const": "plane_coincident"},
              "a": {"type": "string"},
              "b": {"type": "string"},
              "reverse": {"type": "boolean", "default": false}
            }
          },
          {
            "type": "object",
            "required": ["type", "a", "b"],
            "additionalProperties": false,
            "properties": {
              "type": {"const": "axial"},
              "a": {"type": "string"},
              "b": {"type": "string"}
            }
          },
          {
            "type": "object",
            "required": ["type", "a", "b", "value"],
            "additionalProperties": false,
            "properties": {
              "type": {"const": "distance"},
              "a": {"type": "string"},
              "b": {"type": "string"},
              "value": {"type": "number"}
            }
          }
        ]
      }
    }
  }
}
```

## 3. 端口与语义引用

`a` / `b` 使用 `part:port` 形式，不是裸拓扑索引：

| 引用 | 含义 |
|---|---|
| `bracket:top_face` | 支架的顶面 |
| `bracket:bottom_face` | 支架的底面 |
| `shaft:hole_axis` | 轴的孔轴线 |
| `pin:pin_axis` | 销的轴线 |
| `bracket:mount_face` | 具名安装面 |

端口由零件的命名特征或选择器解析结果提供；Phase 3 需要与 Phase 2 的选择器共享解析器。

## 4. FreeCAD 原生 Assembly 映射

本机探测（FreeCAD 1.0.0）：

- `Assembly::AssemblyObject` 与 `Assembly::JointGroup` 可创建。
- joint 实际是 `JointGroup` 内的 `App::FeaturePython`，通过 `JointObject.Joint` 设置 `JointType`。
- 原生 `JointType` 包括 `Fixed`、`Revolute`、`Cylindrical`、`Distance` 等；不存在可直接 `addObject` 的 `GroundedJoint` / `PlaneCoincident` / `Axial` 类型。

Phase 3 的映射建议：

| 声明式 mate | 原生编译 |
|---|---|
| `plane_coincident` | `Fixed` 或平面约束（按原生 JointType 能力选择），并设置 `Reference1`/`Reference2` |
| `axial` | `Cylindrical`（允许转动+轴向移动）或 `Revolute`（只允许转动），由 `allow_translation` 参数决定 |
| `distance` | `Distance`，设置 `Distance` 属性 |
| grounded part | `createGroundedJoint` 辅助函数或 `JointType=Fixed` + `ObjectToGround` |

如果原生 Assembly 不可用，回退到 `App::Part + Placement` 的确定性求解，并在返回中注明 `backend: "placement_fallback"`。

## 5. 返回结构

```json
{
  "ok": true,
  "objects_created": ["Assembly", "GroundedJoint"],
  "objects_modified": ["partA", "partB"],
  "placements": {
    "partA": {"position": [0, 0, 0], "axis": [0, 0, 1], "angle_deg": 0},
    "partB": {"position": [0, 0, 12], "axis": [0, 0, 1], "angle_deg": 0}
  },
  "solver": {"status": "solved", "backend": "native_assembly", "iterations": 12},
  "warnings": [],
  "next_actions": ["assembly_inspect", "drawing_create"]
}
```

求解失败时返回 `ok: false`、`solver.status`（`overconstrained` / `not_converged` / `unsupported`）与可操作的修正建议。
