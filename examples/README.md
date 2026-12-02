# 自然语言建模示例

这些示例展示 Agent 如何把一句话变成声明式 Schema，再按 `model_create → assembly_create →
drawing_create → drawing_export` 的顺序调用 MCP 工具。JSON 文件在 `examples/specs/`，可直接作为
工具参数使用。

前置：

```powershell
.\scripts\setup.ps1 -InstallBridge
# PDF/SVG 出图需要 GUI bridge；headless 只支持 DXF
.\scripts\start_gui.ps1
# 或 .\scripts\start.ps1（headless）
```

## 示例 1：建模一块带中心孔的板

自然语言：

> 创建一块 100×60×12 的板，中心一个 Ø8.5 通孔。

Agent 读取 `schema://feature` 后生成 [`specs/plate.json`](specs/plate.json)，调用：

```json
{
  "tool": "model_create",
  "arguments": {"spec": "<specs/plate.json 的内容>"}
}
```

预期 `data`：`object.name="plate"`、`shape.valid=true`、`shape.faces>=7`、
`shape.volume≈71319 mm³`、`selectors` 包含 `sketch:base_profile` 与
`hole:center_hole:inner_cylindrical`。

## 示例 2：把立板固定到板顶面

自然语言：

> 在同一个文档里创建 20×20×30 的立板，然后把立板底面固定在板顶面。

Agent 依次使用 [`specs/riser.json`](specs/riser.json) 和
[`specs/assembly.json`](specs/assembly.json)：

```json
[
  {
    "tool": "model_create",
    "arguments": {"spec": "<specs/riser.json 的内容>", "document": "plate"}
  },
  {
    "tool": "assembly_create",
    "arguments": {"spec": "<specs/assembly.json 的内容>", "document": "plate"}
  },
  {
    "tool": "assembly_inspect",
    "arguments": {"assembly": "bracket_rig", "document": "plate"}
  }
]
```

预期：`bracket_rig` 是 `Assembly::AssemblyObject`；parts 为 `plate`/`riser`；joint `seat`；
riser placement z=12（板厚），`solver.backend="placement"`、`solver.status="solved"`。
需要微调贴面间隙时，把 `mates[0].offset` 改为 5 并调用 `assembly_add_joint`。

## 示例 3：给板出 A4 三视图 PDF

自然语言：

> 给这块板出一张 A4 横向三视图，自动选 ISO 比例，尽量标注，导出 PDF 到 D:\models\plate.pdf。

Agent 读取 `schema://drawing` 后生成 [`specs/drawing.json`](specs/drawing.json)，调用：

```json
[
  {
    "tool": "drawing_create",
    "arguments": {"spec": "<specs/drawing.json 的内容>", "document": "plate"}
  },
  {
    "tool": "drawing_export",
    "arguments": {
      "page": "plate_Drawing",
      "format": "pdf",
      "path": "D:\\models\\plate.pdf",
      "document": "plate"
    }
  },
  {
    "tool": "drawing_inspect",
    "arguments": {"page": "plate_Drawing", "document": "plate"}
  }
]
```

预期：4 个视图（front/top/right/isometric）、`selected_scale` 在 ISO 5455 系列内、
`dimensioning="partial"` 且 `dimensions_applied` 非空；PDF 文件非空。

- **PDF/SVG**：必须由 `scripts\start_gui.ps1` 启动 GUI bridge；headless 会返回
  `GUI_REQUIRED`，不会生成空文件。
- **DXF**：headless 可用，但视图投影为 0 边时返回 `VIEW_GEOMETRY_UNAVAILABLE`，只适合检查
  页面/模板结构，不应作为有效工程图。
- 尺寸是 best-effort：每个视图一个最长边 Distance 尺寸；不声称完整标注。

## 示例 4：自然语言增量修改

自然语言：

> 把板厚改成 20，孔直径改成 Ø12；之后把板厚再改成 25，但保持同一个零件。

Agent 不需要重建 Body，调用：

```json
[
  {
    "tool": "model_modify",
    "arguments": {
      "object": "plate",
      "patch": {"parameters": {"height": 20, "hole_diameter": 12}}
    }
  },
  {
    "tool": "model_modify",
    "arguments": {"object": "plate", "patch": {"parameters": {"height": 25}}}
  }
]
```

`length`/`width` 同步第一个矩形轮廓，`height` 同步第一个 pad，`hole_diameter`/`hole_radius`
同步第一个 pocket 圆与直径/半径约束。Body Name/Placement 保持不变；需要整体替换时可用
`model_create` + `"reuse": true`。

## 示例 5：旋转体（轴套）

自然语言：

> 做一个外径 24、内径 16、长 20 的轴套。

Agent 读取 `schema://feature` 后生成 [`specs/bushing.json`](specs/bushing.json)，调用
`model_create`。`type="revolved"` 使用 sketch 轴 `V_Axis` 旋转 360°；预期体积
π×(12²−8²)×20 ≈ 5026.55 mm³，轴向为 sketch 的 V 轴。

## 示例 6：布尔组合

自然语言：

> 把 block_a 和 block_b 合并；再做一次 common；最后从 block_a 中减去 block_b。

先用 `model_create` 创建两个 prismatic block，然后：

```json
[
  {
    "tool": "model_create",
    "arguments": {"spec": {"name": "fused_blocks", "type": "boolean", "parameters": {},
      "operations": [{"op": "fuse", "objects": ["block_a", "block_b"]}],
      "output": "fused_blocks"}, "document": "block_a"}
  },
  {
    "tool": "model_create",
    "arguments": {"spec": {"name": "cut_blocks", "type": "boolean", "parameters": {},
      "operations": [{"op": "cut", "base": "block_a", "tools": ["block_b"]}],
      "output": "cut_blocks"}, "document": "block_a"}
  }
]
```

`boolean` 结果类型为 `Part::MultiFuse` / `Part::MultiCommon` / `Part::Cut`，不是 PartDesign Body；
不能用 `model_modify` 修改，需重新 `model_create`。

## 示例 7：loft 过渡体

自然语言：

> 做一个 20×20 的底面过渡到 40×40 的顶面，高 20。

Agent 生成 [`specs/loft.json`](specs/loft.json)：两个 XY sketch 分别 `offset=0`/`offset=20`，
`operations=[{"op":"loft","profile":"sketch:bottom","sections":["sketch:top"]}]`。
预期体积 ≈18666.67 mm³。

## 示例 8：双孔板与增量改孔

自然语言：

> 100×60×12 的板，两个 Ø8.5 孔；然后把两个孔都改成 Ø10。

使用 [`specs/plate_two_holes.json`](specs/plate_two_holes.json) 创建，再调用
`model_modify({"object":"plate_two_holes","patch":{"parameters":{"hole_diameter":10}}})`；
`model_modify` 会同步该 pocket sketch 内的所有 circle。

## 示例 9：链式 boolean

自然语言：

> 先把 block_a 和 block_b 合并，再从结果里减去 block_c。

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

最终对象是 `final`（Part::Cut），`features=["merged","final"]`；不能对 boolean 结果调用
`model_modify`。

## 示例 10：显式尺寸与多页图纸

自然语言：

> 给双孔板出 A4 横向三视图，标出总长、总宽和两个孔的直径；再单独出一张 A4 纵向俯视图。

使用 [`specs/drawing_explicit.json`](specs/drawing_explicit.json)：

```json
{
  "source": "plate_two_holes",
  "template": "A4_landscape",
  "views": [{"type": "front"}, {"type": "top"}, {"type": "right"}],
  "dimensions": "explicit",
  "dimension_requests": [
    {"view": "front", "kind": "length"},
    {"view": "front", "kind": "width"},
    {"view": "top", "kind": "diameter"}
  ],
  "output": {"format": "pdf", "path": "D:\\models\\plate_two_holes.pdf"}
}
```

`drawing_create` 返回 `dimensions_detail`（含 `100.0 mm`、`12.0 mm`、`8.5 mm`）。
再次调用 `drawing_create`（A4_portrait / top / dimensions=none）得到第二页；`drawing_inspect`
返回两个页面。PDF/SVG 需要 GUI bridge；多页可按页分别 `drawing_export`。

## 使用 MCP Prompts 快速开始

支持 Prompts 的客户端可直接选择：

- `model_plate`：板 + 中心孔
- `modify_part`：增量改尺寸/孔
- `assembly_bracket`：固定/平面装配（native 或 placement）
- `drawing_part`：三视图 + ISO 比例 + 导出
- `natural_language_demo`：本页完整流程演练

也可以先读 `examples://readme`、`examples://specs` 与 `docs://error-codes`。

## 常见自然语言 → 工具映射

| 自然语言 | 工具序列 |
|---|---|
| “创建 100×60×12 的板，中心 Ø8.5 通孔” | `model_create`（FeatureSpec prismatic） |
| “把板厚改成 20 / 孔改成 Ø12” | `model_modify`（parameters patch） |
| “保持同一个零件，整体换一个 spec” | `model_create` + `reuse=true` |
| “做外径 24、内径 16、长 20 的轴套” | `model_create`（revolved + revolve） |
| “合并/相交/减去两个零件” | `model_create`（boolean fuse/common/cut） |
| “把立板固定在板顶面” | `model_create` → `assembly_create` → `assembly_inspect` |
| “平面留 5 mm 间隙” | `assembly_add_joint`（plane_coincident offset=5） |
| “重新应用装配位置并检查” | `assembly_solve` |
| “列出文档里的装配” | `assembly_list` |
| “出 A4 三视图 PDF，自动比例” | `drawing_create` → `drawing_export` → `drawing_inspect` |
| “检查页面比例和尺寸” | `drawing_inspect` |

## 失败排查

- `ASSEMBLY_PART_UNKNOWN` / `ASSEMBLY_SELECTOR_UNKNOWN_PORT`：检查 `parts[].ref` 与语义端口名。
- `ASSEMBLY_GEOMETRY_UNAVAILABLE`：零件没有对应几何（例如无孔的板没有 `hole_axis`）。
- `DRAWING_SCALE_OVERFLOW`：换更大图纸、减少视图或显式更小比例。
- `GUI_REQUIRED`：PDF/SVG 请用 `.\scripts\start_gui.ps1`；headless 用 DXF。
- `CONNECTION_FAILED`：先 `.\scripts\start.ps1` 或 `.\scripts\start_gui.ps1`，再调用 `bridge_ping`。


## DXF 图纸导入（Phase 12）

示例文件：`examples/dxf/plate_with_holes.dxf`（100×60 mm 外轮廓 + 两个 Ø10 孔）。

```text
drawing_analyze(path="...\examples\dxf\plate_with_holes.dxf")
  → bbox 100×60、hole_count=2、预览 SVG

drawing_import(path="...\examples\dxf\plate_with_holes.dxf", height=10, dry_run=true)
  → FeatureSpec + payload，不写 FreeCAD

drawing_import(path="...\examples\dxf\plate_with_holes.dxf", height=10)
  → 可参数化 PartDesign Body，体积 58429.203673 mm³
```

详细限制与错误码见 `docs/drawing_import.md`。
