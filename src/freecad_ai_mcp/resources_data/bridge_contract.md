# FreeCAD MCP Bridge Contract — Phase 1

> 状态：Phase 4。桥接、只读、建模、placement 装配与 TechDraw 出图方法已定义；Phase 5 打包/示例后续追加。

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

参数：`payload`（编译器产出的 FeatureSpec plan，包含 `name`、`type`、`sketches`、`operations`、
`parameters`、`spec`、可选 `document`）。`type` 为 `prismatic` / `revolved` / `boolean`。
`reuse=true` 时若同名 `PartDesign::Body` 已存在，则保留 Body 身份并重建其子特征；否则创建新
Body（同名时自动加后缀）。boolean 结果不支持 `reuse`。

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
  "reused": false,
  "removed": [],
  "objects_created": ["document:mounting_plate", "Body", "Sketch", "Sketch001", "Pad", "Pocket"],
  "objects_modified": []
}
```

Body 上的 `MCPFeatureSpec` 字符串属性保存原始 FeatureSpec，供 `model.spec` / `model.modify` 使用；
该属性不会出现在 `model_list` 的公共 `parameters` 中。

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

参数：`payload`（编译产物：`name`、`backend`、`parts`、`joints`、`placements`、`warnings`）。
`backend="placement"` 应用确定性 placement；`backend="native"` 创建 GroundedJoint + Fixed joint
（要求 fixed/plane_coincident、offset=0、reverse=false、至少一个 grounded part、两边有 face subelement），
调用 `setJointConnectors` + `AssemblyObject.solve()`；native 失败返回错误，不静默回退。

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

`parts[].source` 必须是已存在的文档对象 Name/Label；bridge 只执行编译后的 placement 或编译后的
native joint 记录，不做选择器解析。native 响应额外包含：

```json
{
  "native": {
    "grounded": ["plate"],
    "moved": {"riser": {"before": {"position": [0, 0, 0]}, "after": {"position": [0, 0, 10]}}},
    "solver_code": 0
  },
  "objects_created": ["bracket_rig", "Ground_plate", "seat"]
}
```

### 4.10 `assembly.add_joint`

参数：`{assembly, joint, parts?, placements?, backend?, warnings?, document?}`。
`joint` 是编译后的 mate 记录（`a`/`b` 为语义端口）；`parts`/`placements` 用于同步新增零件。
placement backend 重新应用全局 placement；native backend 用原始 `subelement` 创建 Fixed joint 并运行
`AssemblyObject.solve()`。

响应：`{ok, assembly, joint, parts, backend, placements, solver, warnings,
objects_created, objects_modified}`。同名 joint 替换 metadata；native 响应附 `native` 数据。

### 4.11 `assembly.solve`

参数：`{assembly, document?, store_prev?}`。placement 重新应用已存 placement 解、`recompute()` 并校验；
native 调用 `AssemblyObject.solve()`，不重放 placement。
响应：`{ok, assembly, backend, placements, solver, warnings, objects_created,
objects_modified}`；`store_prev=true` 时附 `previous`。native 附 `native{solver_code}`。
`PLACEMENT_MISMATCH:<ref>` 表示 placement 零件在 bridge 之外被移动，`solver.status` 变为 `partial`。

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

### 4.14 `drawing.geometry`

内部方法：由 MCP 编译器在 `drawing_create` 前调用，不是公开 MCP 工具。

```json
{"document": "Plate", "source": "Plate"}
```

响应：

```json
{
  "ok": true,
  "document": {"name": "Plate", "label": "Plate", "active": "Plate", "object_count": 15},
  "source": {
    "name": "Plate", "label": "Plate", "type": "PartDesign::Body",
    "objects": ["Plate"], "features": ["plate_profile", "plate_profile_Pad"]
  },
  "bbox": {"x": [-50, 50], "y": [-30, 30], "z": [0, 12], "size": [100, 60, 12]},
  "size": [100, 60, 12],
  "warnings": [],
  "objects_created": [], "objects_modified": []
}
```

`source` 可为零件/特征，也可为 `Assembly::AssemblyObject`；装配 source 的 bbox 是成员 shape 的并集。

### 4.15 `drawing.create`

参数：`payload`（MCP 编译器产出的比例、布局、模板、视图与输出意图）。关键字段：
`source`、`template`、`scale`、`scale_factor`、`scale_source`、`views[]`（semantic direction、
`x_direction`、`x`/`y` mm）、`dimensions`（none/auto/explicit）、`output`。

响应：

```json
{
  "ok": true,
  "page": {"name": "Plate_Drawing", "label": "Plate Drawing", "type": "TechDraw::DrawPage",
           "template": "A4_landscape", "template_path": "...A4_Landscape_TD.svg",
           "scale": "1:1", "scale_factor": 1.0},
  "views": [{"name": "Front", "label": "Front", "type": "front", "scale": "1:1",
             "x": 81.75, "y": 68.25, "direction": [0, -1, 0], "x_direction": [1, 0, 0],
             "edges": 4}],
  "selected_scale": "1:1",
  "scale_source": "auto",
  "dimensioning": "partial",
  "dimensions_applied": ["front_length", "top_length", "right_length"],
  "features_uncovered": ["all_model_features", "plate_profile"],
  "output": {"format": "pdf", "path": "D:\\drawings\\plate.pdf"},
  "warnings": ["DRAWING_DIMENSIONS_PARTIAL"],
  "objects_created": ["Plate_Drawing", "DrawingTemplate", "Front", "Top", "Right", "Front_Dim"],
  "objects_modified": []
}
```

`dimensioning` 不会返回 `"complete"`：auto/explicit 是 best-effort，未覆盖特征放入
`features_uncovered`。GUI 模式下每个视图尝试一个最长边 Distance 尺寸；headless 下视图投影为 0 边，
返回 `DIMENSIONING_REQUIRES_GUI`。

### 4.16 `drawing.export`

参数：`{page, format, path, document?, overwrite?}`。`format` 必须与路径扩展名一致。

- PDF/SVG：依赖 `TechDrawGui`，headless 返回 `GUI_REQUIRED`（-32007），不会写空文件；GUI 模式调用
  `TechDrawGui.exportPageAsPdf` / `exportPageAsSvg`。
- DXF：`TechDraw.writeDXFPage`，headless 可用；若视图没有投影边则附 `VIEW_GEOMETRY_UNAVAILABLE`。
- 已存在文件且 `overwrite=false` → `CONFLICT`。

响应：

```json
{"ok": true, "page": {"name": "Plate_Drawing", "label": "Plate Drawing", "scale": 1.0},
 "format": "pdf", "path": "D:\\drawings\\plate.pdf", "bytes": 243450,
 "warnings": [], "objects_created": [], "objects_modified": ["Plate_Drawing"]}
```

### 4.17 `drawing.inspect`

参数：`{page?, document?}`；省略 `page` 时返回文档内全部 TechDraw 页面。

响应：

```json
{
  "ok": true,
  "document": {"name": "Plate", "label": "Plate", "active": "Plate", "object_count": 18},
  "pages": [{
    "name": "Plate_Drawing", "label": "Plate Drawing", "type": "TechDraw::DrawPage",
    "template_path": "...", "scale": "1:1", "scale_factor": 1.0, "source": "Plate",
    "dimensioning": "partial", "dimensions_applied": ["front_length"],
    "output": {"format": "pdf", "path": "D:\\drawings\\plate.pdf"},
    "last_export": {"format": "pdf", "path": "...", "bytes": 243450, "exists": true},
    "views": [{"name": "Front", "label": "Front", "scale": 1.0, "x": 81.75, "y": 68.25,
               "direction": [0, -1, 0], "x_direction": [1, 0, 0], "edges": 4, "state": ["Up-to-date"]}],
    "dimensions": [{"name": "Front_Dim", "label": "Front length", "text": "100.0 mm",
                    "state": ["Up-to-date"]}]
  }],
  "warnings": [], "objects_created": [], "objects_modified": []
}
```

### 4.18 `model.spec`

内部方法：返回 Body 上保存的 FeatureSpec（供 `model_modify` 读取）。

```json
{"document": "plate", "object": "plate"}
```

响应：`{ok, document, object:{name,label,type}, spec, warnings, objects_created, objects_modified}`。
无存储 spec 时返回 `NOT_FOUND`，并建议用 `model_create` 重建。

### 4.19 `model.modify`

参数：`{object, payload, document?}`。`payload` 是完整 patched FeatureSpec plan（含 `spec`）。
bridge 解析 Body，删除其子 Sketch/Pad/Pocket/Fillet/Chamfer（保留 Origin），再按 payload 重建；
Body Name/Label/Placement 不变，因此 assembly/drawing 对 Body 的引用保持有效。

响应与 `model.create` 相同，并附 `reused: true`、`removed: [old child names]`、
`objects_modified: [body.Name]`。典型失败：`NOT_FOUND`（Body）、`CONFLICT`（非 Body）、
`OPERATION_FAILED`（重建后 B-Rep 无效）。重建不是事务性的：若新 spec 在 FreeCAD 构建阶段失败，
旧子特征可能已被移除；MCP 编译器会先完成 schema/feasibility 校验以降低该风险。

### 4.20 `revolved` / `boolean` 产物

- `type="revolved"`：PartDesign Body 内创建 Sketch + `PartDesign::Revolution`；
  `operations=[{"op":"revolve","sketch":"sketch:<name>","axis":"V_Axis|H_Axis|N_Axis",
  "angle":360,"midplane":false,"reversed":false}]`。profile 必须完全位于 sketch 轴一侧。
- `type="boolean"`：`operations=[{"op":"fuse|common","objects":[name,...]}]` 或
  `[{"op":"cut","base":name,"tools":[name,...]}]`；产物为 `Part::MultiFuse` /
  `Part::MultiCommon` / `Part::Cut`，不是 PartDesign Body，因此 `model.modify` 不适用。
- 编译期错误：`REVOLVE_*`、`BOOLEAN_SOURCES_INVALID`、`BOOLEAN_OPERATION_MISMATCH`、
  `TYPE_OPERATION_MISMATCH`；bridge 解析源对象失败返回 `NOT_FOUND`。

### 4.21 `lofted` / 链式 boolean / 多孔

- `type="lofted"`：sketch 带 `offset`（沿平面法向），bridge 创建 `PartDesign::AdditiveLoft`：
  `Profile = sketch[profile]`，`Sections = [sketch[name] for name in sections]`，可选 `Ruled/Closed/Midplane`。
  所有 section 必须同一 plane 且 offset 不同。
- `type="boolean"` 支持多个操作：每个 fuse/common/cut 可带 `name` 作为结果对象名，后续操作可引用前面
  的结果。bridge 按顺序创建 `Part::MultiFuse/MultiCommon/Cut`，最终对象是最后一个操作；引用未来结果
  由编译器返回 `BOOLEAN_FORWARD_REFERENCE`。
- 多孔：一个 pocket sketch 可包含多个 circle；`model_modify` 的 hole_diameter/radius 同步该 pocket
  sketch 内全部 circle。

### 4.22 尺寸与多页（Phase 10）

- `drawing.create` payload 可带 `dimension_requests[{view,kind,all}]`。GUI 下：
  - `auto`：最长线边 Distance + 所有投影圆 Diameter。
  - `explicit`：按请求施加 `longest/length/width/diameter/radius/chain`。
  - 通过 `view.getEdgeByIndex(i)` 读取全部投影边（`getVisibleEdges()` 只含轮廓，孔圆需用前者）。
- 响应新增 `dimensions_detail[{view,kind,label,text}]`；每个 view 的 `dimensions[]` 列出生效尺寸。
- `dimensioning` 始终 `"partial"`；headless 返回 `DIMENSIONING_REQUIRES_GUI`，不伪造尺寸。
- 多页：每次 `drawing.create` 创建独立 page（同名自动后缀）；`drawing.inspect` 列出全部 page；
  `drawing.export` 按 page 逐页导出。没有跨页单 PDF 的隐式合并。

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
| `model_modify` | `model_modify` | `model.modify` |
| `model_inspect` | `model_inspect` | `model.inspect` |
| `model_list` | `model_list` | `model.list` |
| —（编译器内部） | — | `model.spec` |
| `assembly_create` | `assembly_create` | `assembly.create` |
| `assembly_add_joint` | `assembly_add_joint` | `assembly.add_joint` |
| `assembly_solve` | `assembly_solve` | `assembly.solve` |
| `assembly_inspect` | `assembly_inspect` | `assembly.inspect` |
| `assembly_list` | `assembly_list` | `assembly.list` |
| —（编译器内部） | — | `assembly.geometry` |
| `drawing_create` | `drawing_create` | `drawing.create` |
| `drawing_export` | `drawing_export` | `drawing.export` |
| `drawing_inspect` | `drawing_inspect` | `drawing.inspect` |
| —（编译器内部） | — | `drawing.geometry` |

命名裁决：

- Phase 1 采用 `domain_action` 形式（`bridge_*` / `document_*`），与规格 §1.4 一致；上表保留规格短名映射。
- `document_list` / `document_inspect` 是**文档级**只读工具；Phase 2 的 `model_list` / `model_inspect` 是**零件级**工具，可委托给文档检查结果，但不会暴露低层 `addObject`/`makeBox` 映射。
- Phase 3 的 `assembly_*` 只接受编译后的语义端口与 placement；`assembly.geometry` 仅供编译器内部使用，`FaceN` 证据不会回传 MCP 工具输入/输出。
- Phase 4 的 `drawing_*` 只接受语义视图方向与 ISO 比例；`drawing.geometry` 仅供编译器内部使用，TechDraw 投影边名（`EdgeN`）不作为公开输入。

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
