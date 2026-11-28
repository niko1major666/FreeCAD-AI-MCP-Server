# AssemblySpec — 声明式装配 Schema

> 状态：Phase 3.5。`backend=placement`（默认/auto）与 `backend=native`（fixed / plane_coincident，
> offset=0，至少一个 grounded part）均已实现；axial/distance 原生仍不支持。
> MCP Resource：`schema://assembly`

## 1. 目标

LLM 不输出 placement 矩阵，只声明“哪个零件与哪个零件以什么关系连接”，并以 `parts[].source` 把语义 `ref` 绑定到文档里已存在的对象。编译器负责求解并以**显式全局 placement** 的形式产出 bridge payload（见 `docs/PHASE_3_PLAN.md` §3/§7）。

设计约束：

1. **placement 优先**：`backend=placement` 是默认且唯一已实现的求解后端。
2. **语义端口**：mate 的 `a`/`b` 只接受 `<part_ref>:<port>`，不接受 `Face6`/`Edge12` 之类的裸拓扑索引。
3. **不猜几何**：编译器不 import FreeCAD；需要真实几何时由 bridge 侧回填端口坐标系（Phase 3B）。

## 2. JSON Schema

完整机器可读版本：[`assembly_spec.json`](./assembly_spec.json)（`$id: schema://assembly`，Draft 2020-12）。结构摘要：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `name` | identifier | ✔ | 装配名 |
| `document` | string |  | 目标文档名 |
| `backend` | `placement` \| `auto` \| `native`，默认 `placement` |  | 见 §5 |
| `parts` | array，`minItems: 1` | ✔ | 见 §2.1 |
| `mates` | array，可为空 | ✔ | 见 §2.2 |
| `placements` | `{ref: placement}` |  | 每个零件的显式初始 placement |

`identifier` 为 `^[A-Za-z_][A-Za-z0-9_]{0,63}$`；`placement = {position[3], axis[3]=+Z, angle_deg=0}`。

### 2.1 parts[]

| 字段 | 类型 | 说明 |
|---|---|---|
| `ref` | identifier | 语义 id，mate 里唯一可引用的名字；**不是**文档对象名 |
| `source` | string，默认等于 `ref` | 已存在的文档对象名/label；只接受对象名，不接受拓扑 |
| `grounded` | bool，默认 `false` | 固定件，保持自身 placement，作为 mate 图的根 |
| `placement` | placement | 该零件的显式 placement，优先于 `placements[ref]` |

### 2.2 mates[]

| `type` | 必填 | 可选 | 语义 |
|---|---|---|---|
| `fixed` | `type`,`a`,`b` | `id`,`offset` | 刚性固定：子件端面贴合父件端面（法向镜像） |
| `plane_coincident` | `type`,`a`,`b` | `id`,`offset`,`reverse` | 与 `fixed` 在 Phase 3A 同为刚性解；`reverse=true` 保持同向法向 |
| `axial` | `type`,`a`,`b` | `id`,`allow_translation`,`offset` | 轴对齐；Phase 3A 只做共线对齐，轴向平移自由度保留 |
| `distance` | `type`,`a`,`b`,`value` | `id` | 端面间标量距离 |

> Phase 3A 的 placement 求解器只实现 `fixed` / `plane_coincident` 的刚性求解；`axial` / `distance`
> 会被编译为约束记录并附 `ASSEMBLY_MATE_NOT_SOLVED` 警告（不静默忽略）。

## 3. 端口与语义引用

语法：`<part_ref>:<port>`，`part_ref` 必须与某个 `parts[].ref` 完全一致。

| 端口 | 谓词 | 解析结果 |
|---|---|---|
| `top_face` / `topmost_planar_face` | 平面、法向 ≈ +Z、面积最大 | 平面端口 |
| `bottom_face` / `bottommost_planar_face` | 平面、法向 ≈ -Z、面积最大 | 平面端口 |
| `mount_face:<name>` | 具名安装面（来自 FeatureSpec） | 具名平面端口 |
| `hole_axis` | 圆柱面，最小半径/最长 | 轴端口 |
| `cylindrical_face` | 最宽圆柱面 | 轴端口 |
| `pin_axis` | 具名特征圆柱面 | 轴端口 |

解析失败的错误码（结构化，带 `hint` 与 `available_selectors`）：

| code | 触发条件 |
|---|---|
| `ASSEMBLY_SELECTOR_SYNTAX` | 空串 / 缺少 `:` / 段数或大小写不合法 |
| `ASSEMBLY_SELECTOR_UNKNOWN_PORT` | 端口名不在上表 |
| `ASSEMBLY_PART_UNKNOWN` | `part_ref` 不在 `parts[]` |
| `ASSEMBLY_RAW_TOPOLOGY` | 出现 `Face6`/`Edge12`/`Vertex3` 等裸拓扑段 |

## 4. 完整示例：两零件固定配合

两块已有的板 `Plate`、`Riser`，先固定底座再贴合立板：

```json
{
  "name": "bracket_rig",
  "backend": "placement",
  "parts": [
    {"ref": "plate", "source": "Plate", "grounded": true,
     "placement": {"position": [0, 0, 0], "axis": [0, 0, 1], "angle_deg": 0}},
    {"ref": "riser", "source": "Riser"}
  ],
  "mates": [
    {"id": "seat", "type": "fixed", "a": "plate:topmost_planar_face", "b": "riser:bottommost_planar_face", "offset": 0.0}
  ]
}
```

编译产出（key 顺序稳定，`payload()` 可直接交给 bridge）：

```json
{
  "name": "bracket_rig",
  "backend": "placement",
  "parts": [
    {"ref": "plate", "source": "Plate", "grounded": true,
     "placement": {"position": [0.0, 0.0, 0.0], "axis": [0.0, 0.0, 1.0], "angle_deg": 0.0}},
    {"ref": "riser", "source": "Riser", "grounded": false,
     "placement": {"position": [0.0, 0.0, 10.0], "axis": [0.0, 0.0, 1.0], "angle_deg": 0.0}}
  ],
  "joints": [
    {"name": "seat", "type": "fixed",
     "a": {"part": "plate", "port": "topmost_planar_face", "kind": "planar"},
     "b": {"part": "riser", "port": "bottommost_planar_face", "kind": "planar"},
     "offset": 0.0, "reverse": false}
  ],
  "placements": {"plate": {"position": [0.0, 0.0, 0.0], "axis": [0.0, 0.0, 1.0], "angle_deg": 0.0},
                 "riser": {"position": [0.0, 0.0, 10.0], "axis": [0.0, 0.0, 1.0], "angle_deg": 0.0}},
  "warnings": []
}
```

上面的 z=10 来自“plate 顶面在局部 z=10、riser 底面在局部 z=0”；端口坐标系由几何提供方给出，
编译器只做 `child.Placement = target_frame * child_frame.inverse()` 的确定性合成。

## 5. backend 决策（对齐 `PHASE_3_PLAN.md` §7）

| Spec `backend` | 行为 |
|---|---|
| `placement`（默认） | 跳过原生，纯确定性 placement 数学 |
| `auto` | 当前等价于 `placement`，并附 `ASSEMBLY_BACKEND_PLACEMENT` 警告 |
| `native` | 创建 `GroundedJoint` + `Fixed` 原生 joint；要求 `fixed`/`plane_coincident`、`offset=0`、`reverse=false`、至少一个 grounded part，并且 geometry 为两边返回 face subelement。调用 `setJointConnectors` + `AssemblyObject.solve()`；失败不静默回退 |

原生 Joint 的创建配方见 `PHASE_3_PLAN.md` §5；Phase 3.5 的 movement assertion 与验收见
`docs/PHASE_3_5_REPORT.md`。

native 编译期错误：

| code | 触发 |
|---|---|
| `ASSEMBLY_NATIVE_GROUND_REQUIRED` | 没有 `grounded:true` 的零件 |
| `ASSEMBLY_NATIVE_UNSUPPORTED_MATE` | axial/distance、offset≠0 或 reverse=true |
| `ASSEMBLY_NATIVE_GEOMETRY_REQUIRED` | 端口没有解析到 `FaceN` subelement |

## 6. 返回结构

```json
{
  "ok": true,
  "objects_created": ["Assembly"],
  "objects_modified": ["Plate", "Riser"],
  "placements": {"plate": {"position": [0, 0, 0]}, "riser": {"position": [0, 0, 10]}},
  "solver": {"status": "solved", "backend": "placement", "iterations": 0},
  "warnings": [],
  "next_actions": ["assembly_inspect", "drawing_create"]
}
```

编译期（无 FreeCAD）返回中的 `solver.backend` 恒为 `placement`；`status` 取 `solved`（全部 mate 已求解）
或 `partial`（存在未求解的 `axial`/`distance`），失败时 `ok:false` + `code`/`hint`/`available_selectors`。
