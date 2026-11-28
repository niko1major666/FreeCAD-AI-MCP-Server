# FreeCAD MCP Bridge Contract — Phase 1

> 状态：Phase 3B。桥接、只读、建模与 placement-first 装配方法已定义；Phase 4 出图方法后续追加。

## 1. 传输

- TCP，默认绑定 `127.0.0.1`。
- NDJSON：每行一条 JSON-RPC 2.0 消息，UTF-8。
- 单行上限 4 MiB；超过返回 `-32700` 并关闭连接。
- 客户端超时 60 秒；bridge 调度器等待 65 秒，保证客户端先超时。
- 端口：默认 `0`（由系统分配）；实际端口写入状态文件。

## 2. 状态文件

路径：`%APPDATA%\FreeCAD\FreeCADMCPBridge\bridge.json`。

```json
{
  "protocol": 1,
  "backend": "headless",
  "host": "127.0.0.1",
  "port": 51234,
  "token": "…",
  "pid": 12345,
  "freecad_version": "1.0.0",
  "gui": false,
  "assembly_available": true,
  "addon_version": "0.1.0",
  "started_at": "2026-11-27T00:00:00+00:00"
}
```

覆盖方式：

| 环境变量 | 作用 |
|---|---|
| `FREECAD_MCP_STATE_DIR` | 状态目录 |
| `FREECAD_MCP_STATE_FILE` | 直接指定 `bridge.json` |
| `FREECAD_MCP_BACKEND` | `headless`（默认）/ `gui`（仅状态展示） |
| `FREECAD_MCP_HOST` / `PORT` / `TOKEN` | 覆盖连接参数 |
| `FREECAD_MCP_TIMEOUT` | 客户端超时秒数 |

## 3. 认证

连接后的第一帧必须是 `auth`，5 秒内发送：

```json
{"jsonrpc":"2.0","id":1,"method":"auth","params":{"token":"<token>"}}
```

成功：

```json
{"jsonrpc":"2.0","id":1,"result":{"auth":true,"protocol":1,"backend":"headless","freecad_version":"1.0.0"}}
```

失败后关闭连接：

```json
{"jsonrpc":"2.0","id":1,"error":{"code":-32005,"message":"Authentication failed"}}
```

## 4. 方法

### 4.1 `bridge.ping`

请求：

```json
{"jsonrpc":"2.0","id":2,"method":"bridge.ping","params":{}}
```

响应：

```json
{
  "ok": true,
  "backend": "headless",
  "freecad_version": "1.0.0",
  "gui": false,
  "assembly_available": true,
  "protocol": 1
}
```

### 4.2 `bridge.status`

响应：

```json
{
  "ok": true,
  "backend": "headless",
  "pid": 12345,
  "documents": 1,
  "active_document": "Phase1Sample",
  "queue_depth": 0,
  "freecad_version": "1.0.0",
  "gui": false,
  "assembly_available": true
}
```

### 4.3 `documents.list`

响应：

```json
{
  "ok": true,
  "documents": [
    {"name": "Phase1Sample", "label": "Phase1Sample", "file": "D:\\models\\Phase1Sample.FCStd", "active": true, "objects_count": 2}
  ],
  "active": "Phase1Sample"
}
```

没有文档时返回空数组，不是错误。

### 4.4 `documents.inspect`

参数：`document`（可选，默认活动文档）、`include_shape`（默认 true）。

响应：

```json
{
  "ok": true,
  "document": {"name": "Phase1Sample", "label": "Phase1Sample", "file": "...", "active": true, "object_count": 2},
  "objects": [
    {
      "name": "Box",
      "label": "Box",
      "type": "Part::Box",
      "parent": null,
      "visible": true,
      "shape": {"valid": true, "solids": 1, "faces": 6, "edges": 12, "vertices": 8, "volume": 72000.0},
      "placement": {"position": [0, 0, 0], "axis": [0, 0, 1], "angle_deg": 0},
      "parameters": {"Length": 100.0, "Width": 60.0, "Height": 12.0}
    }
  ],
  "tree": [{"name": "Box", "label": "Box", "type": "Part::Box", "children": []}],
  "warnings": []
}
```

错误：

- 无活动文档：`NO_DOCUMENT`（`-32006`）。
- 指定文档不存在：`NOT_FOUND`（`-32001`）。

### 4.5 `model.create`

参数：`payload`（编译器产出的 FeatureSpec plan，包含 `name`、`sketches`、`operations`、`parameters`、可选 `document`）。

响应（bridge 原始 payload；MCP 层再包信封）：

```json
{
  "ok": true,
  "document": {"name": "mounting_plate", "label": "mounting_plate", "created": true, "active": "mounting_plate"},
  "object": {"name": "Body", "label": "Body", "type": "PartDesign::Body", "tip": "Pocket"},
  "shape": {"valid": true, "solids": 1, "faces": 7, "edges": 15, "vertices": 10, "volume": 71319.059792},
  "valid": true,
  "sketches": ["Sketch", "Sketch001"],
  "features": ["Pad", "Pocket"],
  "selectors": ["sketch:base_profile", "hole:center_hole:inner_cylindrical"],
  "warnings": [],
  "objects_created": ["document:mounting_plate", "Body", "Sketch", "Sketch001", "Pad", "Pocket"],
  "objects_modified": []
}
```

失败：schema/选择器/几何可行性错误由 MCP 编译器在调用 bridge 前返回；bridge 端的 `OPERATION_FAILED` 表示 FreeCAD 构建失败（如无效 B-Rep、fillet 选择器命中 0 条边）。

### 4.6 `model.inspect`

参数：`object?`（Body/Part 的 Name）、`document?`、`include_shape?`（默认 true）。

响应：

```json
{
  "ok": true,
  "document": {"name": "mounting_plate", "label": "mounting_plate", "active": true, "object_count": 8},
  "model": {
    "name": "Body",
    "label": "Body",
    "type": "PartDesign::Body",
    "role": "body",
    "shape": {"valid": true, "solids": 1, "faces": 7, "edges": 15, "vertices": 10},
    "features": [{"name": "Pad", "label": "Pad", "type": "PartDesign::Pad", "role": "feature"}],
    "selectors": ["hole:center_hole:inner_cylindrical"]
  },
  "warnings": [],
  "objects_created": [],
  "objects_modified": []
}
```

### 4.7 `model.list`

参数：`document?`、`include_shape?`（默认 false）。

响应：

```json
{
  "ok": true,
  "document": {"name": "mounting_plate", "label": "mounting_plate", "active": true, "object_count": 8},
  "objects": [
    {"name": "Body", "label": "Body", "type": "PartDesign::Body", "parent": null, "role": "body", "parameters": {}},
    {"name": "Pad", "label": "Pad", "type": "PartDesign::Pad", "parent": "Body", "role": "feature", "parameters": {"Length": 12.0}}
  ],
  "tree": [{"name": "Body", "label": "Body", "type": "PartDesign::Body", "children": []}],
  "active": "mounting_plate",
  "objects_created": [],
  "objects_modified": []
}
```

### 4.8 `assembly.geometry`

内部方法：由 MCP 编译器在 `assembly_create` / `assembly_add_joint` 前调用，不是公开 MCP 工具。
输入中的 `ports` 只接受语义端口名（`topmost_planar_face`、`bottommost_planar_face`、
`hole_axis`、`cylindrical_face`、`pin_axis`、`mount_face:<name>`），绝不接受 `FaceN`/`EdgeN`。

```json
{
  "document": "bracket",
  "parts": [
    {"ref": "plate", "source": "Plate", "ports": ["topmost_planar_face"]},
    {"ref": "riser", "source": "Riser", "ports": ["bottommost_planar_face"]}
  ]
}
```

响应中的 `parts` 就是 Phase 3A 编译器的 geometry 注入契约；端口坐标系是**零件局部坐标**
（不包含 `part.Placement`，bridge 返回前用 placement 的逆变换消除 `Shape` 自带的 placement），
`subelement` 仅是 bridge 内部证据，不会出现在 MCP 工具输入/输出中：

```json
{
  "ok": true,
  "document": {"name": "bracket", "label": "bracket", "active": "bracket", "object_count": 4},
  "parts": {
    "plate": {
      "topmost_planar_face": {
        "origin": [0, 0, 10], "z": [0, 0, 1], "x": [1, 0, 0],
        "subelement": "Face6",
        "evidence": {"surface": "plane", "area": 2400.0, "centroid": [0, 0, 10]}
      }
    }
  },
  "details": {
    "plate": {
      "source": "Plate", "label": "Plate", "type": "Part::Box",
      "placement": {"position": [0, 0, 0], "axis": [0, 0, 1], "angle_deg": 0},
      "shape": {"valid": true, "solids": 1, "faces": 6, "edges": 12, "vertices": 8},
      "warnings": []
    }
  },
  "warnings": [],
  "objects_created": [],
  "objects_modified": []
}
```

失败：`NO_DOCUMENT`、`NOT_FOUND`（part source）、`CONFLICT`（重复 ref）、`INVALID_PARAMS`。
端口命中 0 个面时返回 `GEOMETRY_PORT_MISSING:<ref>:<port>` 警告，由编译器转为
`ASSEMBLY_GEOMETRY_UNAVAILABLE` / `status:"partial"`，不静默成功。

### 4.9 `assembly.create`

参数：`payload`（Phase 3A 编译产物：`name`、`backend`、`parts`、`joints`、`placements`、`warnings`）。
只实现 `backend="placement"`；`native` 返回 `UNSUPPORTED`，不静默回退。

响应：

```json
{
  "ok": true,
  "assembly": {"name": "bracket_rig", "label": "bracket_rig", "type": "Assembly::AssemblyObject"},
  "document": {"name": "bracket", "label": "bracket", "active": "bracket", "object_count": 5},
  "parts": [
    {"ref": "plate", "source": "Plate", "label": "Plate", "grounded": true,
     "placement": {"position": [0, 0, 0], "axis": [0, 0, 1], "angle_deg": 0}},
    {"ref": "riser", "source": "Riser", "label": "Riser", "grounded": false,
     "placement": {"position": [0, 0, 10], "axis": [0, 0, 1], "angle_deg": 0}}
  ],
  "joints": [{"name": "seat", "type": "fixed", "a": {"part": "plate", "port": "topmost_planar_face", "kind": "planar"},
              "b": {"part": "riser", "port": "bottommost_planar_face", "kind": "planar"}, "offset": 0.0, "reverse": false}],
  "backend": "placement",
  "placements": {"plate": {"position": [0, 0, 0]}, "riser": {"position": [0, 0, 10]}},
  "solver": {"status": "solved", "backend": "placement", "iterations": 0},
  "warnings": [],
  "objects_created": ["bracket_rig"],
  "objects_modified": ["Plate", "Riser"]
}
```

`parts[].source` 必须是已存在的文档对象 Name/Label；bridge 只执行编译后的 placement，
不做选择器解析，也不创建原生 JointGroup 约束。

### 4.10 `assembly.add_joint`

参数：`{assembly, joint, parts?, placements?, backend?, warnings?, document?}`。
`joint` 是编译后的 mate 记录（`a`/`b` 为语义端口）；`parts`/`placements` 用于同步新增零件
并重新应用全局 placement。

响应：`{ok, assembly, joint, parts, backend, placements, solver, warnings,
objects_created, objects_modified}`。同名 joint 替换旧记录；不创建原生 Joint。

### 4.11 `assembly.solve`

参数：`{assembly, document?, store_prev?}`。重新应用已存的 placement 解、`recompute()` 并校验。
响应：`{ok, assembly, backend, placements, solver, warnings, objects_created,
objects_modified}`；`store_prev=true` 时附 `previous`（重应用前的 placements）。
`PLACEMENT_MISMATCH:<ref>` 表示零件在 bridge 之外被移动，`solver.status` 变为 `partial`。

### 4.12 `assembly.inspect`

参数：`{assembly, document?}`。响应：

```json
{
  "ok": true,
  "assembly": {"name": "bracket_rig", "label": "bracket_rig", "type": "Assembly::AssemblyObject"},
  "parts": [{"ref": "plate", "source": "Plate", "label": "Plate", "grounded": true,
             "placement": {"position": [0, 0, 0], "axis": [0, 0, 1], "angle_deg": 0}}],
  "joints": [{"name": "seat", "type": "fixed", "a": {"part": "plate", "port": "topmost_planar_face", "kind": "planar"},
              "b": {"part": "riser", "port": "bottommost_planar_face", "kind": "planar"}}],
  "backend": "placement",
  "solver": {"status": "solved", "backend": "placement", "iterations": 0},
  "warnings": [],
  "objects_created": [],
  "objects_modified": []
}
```

### 4.13 `assembly.list`

参数：`{document?}`。响应：

```json
{
  "ok": true,
  "document": {"name": "bracket", "label": "bracket", "active": "bracket", "object_count": 5},
  "assemblies": [
    {"name": "bracket_rig", "label": "bracket_rig", "type": "Assembly::AssemblyObject",
     "parts": ["plate", "riser"], "joints": ["seat"], "backend": "placement"}
  ],
  "warnings": [],
  "objects_created": [],
  "objects_modified": []
}
```

没有装配时返回空数组，不是错误。

## 5. MCP 工具信封与命名映射

MCP 工具不直接返回 bridge 的原始 payload，而是统一包一层：

```json
{
  "ok": true,
  "objects_created": [],
  "objects_modified": [],
  "warnings": [],
  "next_actions": ["document_list"],
  "data": {
    "backend": "headless",
    "freecad_version": "1.0.0",
    "gui": false,
    "assembly_available": true,
    "protocol": 1
  }
}
```

- `data` 是该 bridge 方法的原始结果去掉 `ok/warnings/next_actions` 后的内容。
- 只读工具的 `objects_created/objects_modified` 为空数组；写工具在 Phase 2+ 填充。
- `next_actions` 由 MCP 工具给出可操作的下一步建议。
- 错误以 MCP `isError` 返回；`error.data` 至少含 `suggestion` 与 `retryable`。

命名映射（规格 Phase 1 名称 ↔ MCP 工具 ↔ bridge 方法）：

| 规格 Phase 1 | MCP 工具 | bridge 方法 |
|---|---|---|
| `ping` | `bridge_ping` | `bridge.ping` |
| `status` | `bridge_status` | `bridge.status` |
| `list_documents` | `document_list` | `documents.list` |
| `inspect_document` | `document_inspect` | `documents.inspect` |
| `model_create` | `model_create` | `model.create` |
| `model_inspect` | `model_inspect` | `model.inspect` |
| `model_list` | `model_list` | `model.list` |
| `assembly_create` | `assembly_create` | `assembly.create` |
| `assembly_add_joint` | `assembly_add_joint` | `assembly.add_joint` |
| `assembly_solve` | `assembly_solve` | `assembly.solve` |
| `assembly_inspect` | `assembly_inspect` | `assembly.inspect` |
| `assembly_list` | `assembly_list` | `assembly.list` |
| —（编译器内部） | — | `assembly.geometry` |

命名裁决：

- Phase 1 采用 `domain_action` 形式（`bridge_*` / `document_*`），与规格 §1.4 一致；上表保留规格短名映射。
- `document_list` / `document_inspect` 是**文档级**只读工具；Phase 2 的 `model_list` / `model_inspect` 是**零件级**工具，可委托给文档检查结果，但不会暴露低层 `addObject`/`makeBox` 映射。
- Phase 3 的 `assembly_*` 只接受编译后的语义端口与 placement；`assembly.geometry` 仅供编译器内部使用，`FaceN` 证据不会回传 MCP 工具输入/输出。

## 6. 错误码

| 码 | 名称 | 说明 |
|---|---|---|
| -32700 | PARSE_ERROR | JSON 解析失败/行过长 |
| -32600 | INVALID_REQUEST | JSON-RPC 结构错误 |
| -32601 | METHOD_NOT_FOUND | 未知方法 |
| -32602 | INVALID_PARAMS | 参数错误 |
| -32603 | INTERNAL_ERROR | 未捕获异常 |
| -32000 | OPERATION_FAILED | FreeCAD 操作失败 |
| -32001 | NOT_FOUND | 文档/对象/文件不存在 |
| -32002 | CONFLICT | 冲突 |
| -32003 | UNSUPPORTED | 不支持 |
| -32004 | TIMEOUT | 主线程未及时处理 |
| -32005 | AUTH_FAILED | token 不匹配 |
| -32006 | NO_DOCUMENT | 无活动文档 |
| -32007 | GUI_REQUIRED | 需要 GUI（如 TechDraw PDF 导出） |

错误消息必须可操作，例如：

```json
{"code":-32006,"message":"No active document. Open or create a document first.","data":{}}
```

## 6. 后端与线程

| 后端 | 启动方式 | 执行线程 |
|---|---|---|
| `headless`（默认） | `freecadcmd bridge/headless_bridge.py` | TCP 线程入队；FreeCADCmd 主线程消费 |
| `gui` | FreeCAD addon → FreeCAD MCP workbench → Start | TCP 线程入队；QTimer 在 GUI 主线程消费 |

- 所有 FreeCAD 文档访问都在消费线程中执行。
- 请求串行执行；MCP 客户端不在同一连接上并发发送。
- 长操作会阻塞 FreeCAD；Phase 2 起在编译器中拆分/给出超时提示。

## 7. 版本与安全

- `protocol: 1`。新增方法/字段保持向后兼容；破坏性变更递增。
- 只绑定回环地址；不提供 TLS；token 每次启动随机生成。
- 远程使用请通过 SSH 隧道，不要把端口暴露到公网。
