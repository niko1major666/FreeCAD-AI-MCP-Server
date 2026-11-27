# 工具参考

所有工具名以 `freecad_` 开头。`document` 参数可选，省略时使用活动文档。所有修改工具支持 `dry_run=true`；返回中的 `_transaction.mode` 为 `auto`、`explicit` 或 `preview`。

通用约定：

- 长度单位：mm；角度单位：度。
- 文件路径必须为绝对路径。
- 对象用 FreeCAD 内部 `Name`（不是 Label）引用。
- 删除/关闭需要 `confirm=true`；有依赖的删除需要 `force=true`。

## 连接

### `freecad_status`
返回桥接配置与连接状态，不调用 FreeCAD。用于确认是否找到 token、端口与状态文件。

无参数。示例返回：

```json
{"connected": true, "host": "127.0.0.1", "port": 8765, "state_file": "C:\\Users\\...\\bridge.json", "token_configured": true}
```

### `freecad_ping`
调用 FreeCAD 的 `system.ping`，返回 `app`、`version`、`gui`、`protocol`。

### `freecad_reconnect`
关闭当前连接、重新读取状态文件，再返回状态。FreeCAD 重启或换了端口后使用。

### `freecad_capabilities`
返回插件实现的所有内部方法名（调试用）。

## 场景与对象

### `freecad_scene_summary`
参数：

| 参数 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `include_shape` | bool | false | 是否计算体积/面积/包围盒/拓扑计数（可能较慢） |
| `document` | str? | null | 文档名 |

返回 `document`、`objects`、`selection`。

### `freecad_object_info`
参数：`name`（必填）、`include_shape`（默认 true）、`include_properties`（默认 true）、`document`。
返回单个对象的类型、形状统计与属性。

### `freecad_selection`
返回 GUI 当前选择：`[{"object": "Box", "sub_elements": ["Face1"]}]`。无 GUI 时返回空列表。

### `freecad_object_properties`
参数：`name`、`document`。返回 `PropertiesList` 中的名称、类型与当前值（`Shape` 只显示占位符）。

## 文档

### `freecad_document_list`
列出打开的文档，标记活动文档。

### `freecad_document_create`
参数：`name?`、`label?`。创建并激活新文档；内部名会做安全化处理（非法字符替换为 `_`）。

### `freecad_document_open`
参数：`path`（绝对路径）。打开 `.FCStd` 并激活。

### `freecad_document_save`
参数：`path?`、`overwrite=false`、`document?`。
- 带 `path`：Save As；已存在且不是当前文件时需要 `overwrite=true`。
- 不带 `path`：保存到当前文件；新文档没有路径时报 `-32602`。

### `freecad_document_close`
参数：`confirm=false`、`save=false`、`document?`。
必须 `confirm=true`。`save=true` 会先保存（要求文档已有路径）。

### `freecad_document_activate`
参数：`name`。切换活动文档。

```json
{"name": "freecad_document_save", "arguments": {"path": "D:\\models\\part.FCStd", "overwrite": true}}
```

## 图元

### `freecad_primitive_create`
参数：

| 参数 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `kind` | str | 必填 | `box` / `cylinder` / `sphere` / `cone` / `torus` / `wedge` |
| `length` / `width` / `height` | float | 10 | box、wedge 的尺寸 |
| `radius` | float | 5 | sphere/cylinder/cone/torus 的主半径 |
| `radius2` | float | 2 | cone 的顶半径、torus 的管半径 |
| `angle` | float | 360 | 扫掠角 |
| `name` / `label` | str? | null | 对象名 / 显示名 |
| `position` | `[x,y,z]?` | null | 放置位置 |
| `rotation_axis` | `[x,y,z]?` | null | 旋转轴 |
| `rotation_angle_deg` | float | 0 | 旋转角 |
| `dry_run` | bool | false | 预览后回滚 |

```json
{"kind": "box", "length": 20, "width": 10, "height": 5, "position": [0, 0, 0], "dry_run": true}
```

## 草图

### `freecad_sketch_create`
参数：`body?`、`name?`、`label?`、`plane`（`XY`/`XZ`/`YZ`，默认 `XY`）、`offset`（沿法向 mm）、`dry_run`、`document`。
如果省略 `body`，使用第一个 PartDesign Body；没有则创建一个。

```json
{"body": "Body", "name": "Sketch", "plane": "XY"}
```

### `freecad_sketch_add_geometry`
参数：`sketch`（必填）、`geometry`（必填数组）、`dry_run`、`document`。

几何结构：

| type | 字段 |
|---|---|
| `line` | `start:[x,y]`, `end:[x,y]` |
| `circle` | `center:[x,y]`, `radius` |
| `arc` | `center:[x,y]`, `radius`, `start_angle_deg`, `end_angle_deg` |
| `point` | `point:[x,y]` |
| `rectangle` | `corner1:[x1,y1]`, `corner2:[x2,y2]`；自动加 coincident + 水平/垂直约束 |
| `polyline` | `points:[[x,y],...]`, `closed?`；自动加相邻点 coincident |

```json
{
  "sketch": "Sketch",
  "geometry": [
    {"type": "rectangle", "corner1": [0, 0], "corner2": [40, 20]},
    {"type": "circle", "center": [20, 10], "radius": 5}
  ]
}
```

### `freecad_sketch_add_constraint`
参数：`sketch`、`constraints`（数组）、`dry_run`、`document`。

| type | 字段 |
|---|---|
| `coincident` | `geometry1`, `point1`, `geometry2`, `point2` |
| `horizontal` / `vertical` / `block` | `geometry` |
| `equal` / `parallel` / `perpendicular` / `tangent` | `geometry1`, `geometry2` |
| `radius` / `diameter` | `geometry`, `value` |
| `distance` | `geometry`, `value`（线长）或 `geometry1`,`point1`,`geometry2`,`point2`,`value` |
| `distance_x` / `distance_y` | `geometry1`,`point1`,`value` 或 `geometry1`,`point1`,`geometry2`,`point2`,`value` |
| `angle` | `geometry1`, `geometry2`, `angle_deg` |

几何索引从 0 开始；点索引从 1 开始（1=起点，2=终点）。

```json
{
  "sketch": "Sketch",
  "constraints": [
    {"type": "distance_x", "geometry1": 0, "point1": 1, "geometry2": 0, "point2": 2, "value": 40},
    {"type": "distance_y", "geometry1": 1, "point1": 1, "geometry2": 1, "point2": 2, "value": 20}
  ]
}
```

### `freecad_sketch_validate`
参数：`sketch`、`document`。返回 `solve`（`solve_code`、`fully_constrained`）、几何类型、约束数。

### `freecad_sketch_summary`
参数：`sketch`、`document`。返回 placement、附着平面、几何/约束数量与求解状态。

## PartDesign

### `freecad_body_create`
参数：`name?`、`label?`、`dry_run`、`document`。创建 PartDesign Body。

### `freecad_partdesign_pad`
参数：`sketch`（必填）、`length`（默认 10）、`symmetric`、`reversed`、`midplane`、`name?`、`dry_run`、`document`。
`symmetric=true` 在 FreeCAD 1.0 上映射为 `Midplane`（Pad 没有 `Symmetric` 属性）。

### `freecad_partdesign_pocket`
参数同 Pad；从 Body 中切除。

### `freecad_partdesign_fillet`
参数：`base`（特征名）、`edges`（1 基边号数组）、`radius`（默认 1）、`name?`、`dry_run`、`document`。

### `freecad_partdesign_chamfer`
参数：`base`、`edges`、`size`（默认 1）、`name?`、`dry_run`、`document`。

```json
{"sketch": "Sketch", "length": 8}
{"base": "Pad", "edges": [1, 2], "radius": 2}
```

## 布尔

### `freecad_boolean`
参数：

| 参数 | 类型 | 说明 |
|---|---|---|
| `operation` | str | `cut` / `fuse` / `common` |
| `base` | str? | cut/common/fuse 的基对象 |
| `tool` | str? | cut/common/fuse 的工具对象 |
| `objects` | str[]? | fuse 时可用多对象（`Part::MultiFuse`），至少 2 个 |
| `name` / `label` | str? | 结果对象名/显示名 |
| `refine` | bool | 默认 true，移除共面边 |
| `dry_run` | bool | 预览 |

```json
{"operation": "cut", "base": "Box", "tool": "Cylinder"}
```

## 变换

### `freecad_transform_move`
参数：`object`、`vector:[dx,dy,dz]`、`relative`（默认 true；false 表示绝对设置）、`dry_run`、`document`。

### `freecad_transform_rotate`
参数：`object`、`axis:[x,y,z]`、`angle_deg`、`center?`、`relative`（默认 true）、`dry_run`、`document`。

### `freecad_transform_set_placement`
参数：`object`、`position:[x,y,z]`、`rotation_axis?`、`rotation_angle_deg`、`dry_run`、`document`。

### `freecad_transform_info`
参数：`object`、`document`。返回当前 `placement`。

```json
{"object": "Box", "vector": [10, 0, 0], "relative": true}
{"object": "Box", "axis": [0, 0, 1], "angle_deg": 45}
```

## 导入导出

### `freecad_export`
参数：`path`（绝对路径）、`objects?`（默认导出所有有形状的对象）、`overwrite=false`、`document?`。

支持：`.step` / `.stp` / `.iges` / `.igs` / `.brep` / `.stl` / `.obj` / `.fcstd`。
STL/OBJ 走 Mesh 导出；STEP/IGES/BREP 走 Import；FCStd 走 `saveAs`。

```json
{"path": "D:\\models\\bracket.step", "objects": ["Pad"], "overwrite": true}
```

### `freecad_import`
参数：`path`、`dry_run`、`document`。
支持 STEP/IGES/BREP/STL/OBJ；返回新增对象名。

## 对象属性与删除

### `freecad_object_set_property`
参数：`name`、`property`、`value`、`dry_run`、`document`。

允许：
- `Label`（字符串）
- `Placement`（`{"position":[...], "rotation":{"axis":[...],"angle_deg":...}}`）
- `Visibility`（需要 GUI）
- 数值/角度/长度/布尔/字符串/枚举类型属性（如 `Length`、`Width`、`Height`、`Radius`、`Angle`）

拒绝：`Shape`、`Base`、`Tool`、`Profile`、`Support`、`AttachmentSupport` 等拓扑/链接属性。

```json
{"name": "Box", "property": "Length", "value": 25}
```

### `freecad_object_delete`
参数：`name`、`confirm=false`、`force=false`、`dry_run`、`document`。
有依赖对象时返回 `-32002` 并列出 `dependents`；`force=true` 才继续。

## 事务与历史

### `freecad_transaction_begin`
参数：`label`（默认 `ai-operation`）、`document`。开始显式事务。已有事务时返回 `-32009`。

### `freecad_transaction_commit`
提交显式事务，作为一个 Undo 步骤。

### `freecad_transaction_rollback`
回滚显式事务。

### `freecad_transaction_status`
返回 `active`、`label`、`document`、`has_pending_transaction`、`undo_names`。

### `freecad_undo` / `freecad_redo`
撤销/重做最近一个事务。

### `freecad_history_info`
返回 `undo_mode`、`undo_count`、`undo_names`、`has_pending_transaction`。

## 视图（需要 GUI）

### `freecad_view_fit`
缩放到全部对象。

### `freecad_view_isometric`
等轴测视角。

### `freecad_view_set`
参数：`view` = `top` / `bottom` / `front` / `rear` / `left` / `right` / `isometric` / `axonometric`。

### `freecad_view_screenshot`
参数：`path`（绝对 `.png`）、`width`（默认 1280）、`height`（默认 720）。
调用 `ActiveView.saveImage`，返回文件大小。

```json
{"path": "D:\\models\\preview.png", "width": 1600, "height": 900}
```

## 完整示例：带孔支架

```text
freecad_document_create {"name": "Bracket"}
freecad_transaction_begin {"label": "bracket"}
freecad_sketch_create {"body": "Body", "name": "Outline", "plane": "XY"}
freecad_sketch_add_geometry {"sketch": "Outline", "geometry": [{"type": "rectangle", "corner1": [0,0], "corner2": [80,40]}]}
freecad_sketch_add_constraint {"sketch": "Outline", "constraints": [{"type": "distance_x", "geometry1": 0, "point1": 1, "geometry2": 0, "point2": 2, "value": 80}, {"type": "distance_y", "geometry1": 1, "point1": 1, "geometry2": 1, "point2": 2, "value": 40}]}
freecad_partdesign_pad {"sketch": "Outline", "length": 8}
freecad_sketch_create {"body": "Body", "name": "Hole", "plane": "XY"}
freecad_sketch_add_geometry {"sketch": "Hole", "geometry": [{"type": "circle", "center": [40, 20], "radius": 6}]}
freecad_partdesign_pocket {"sketch": "Hole", "length": 8, "reversed": true}
freecad_partdesign_fillet {"base": "Pad", "edges": [1,2,3,4], "radius": 2}
freecad_transaction_commit
freecad_export {"path": "D:\\models\\bracket.step", "overwrite": true}
```

预览一次修改：

```text
freecad_partdesign_pocket {"sketch": "Hole", "length": 8, "dry_run": true}
```

返回中的 `_transaction.mode` 为 `preview`，文档保持不变。
