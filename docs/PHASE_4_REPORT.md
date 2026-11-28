# Phase 4 Report — 声明式 TechDraw 出图

## 1. 结论

Phase 4 完成：LLM 给出 `DrawingSpec`，MCP 编译器完成 Schema 校验、源对象 bbox 注入、ISO 5455 比例
选择、视图网格布局与输出校验；bridge 创建 TechDraw 页面/模板/视图，GUI 模式下施加 one-per-view
Distance 尺寸并导出 PDF/SVG，headless 可导出 DXF 并对 PDF/SVG 返回 `GUI_REQUIRED`。

- 单元测试：`python -m pytest` → **176 passed**
- Phase 3 回归：`scripts/acceptance_phase3.py` → `PHASE_3_ACCEPTANCE_OK`
- Phase 4 验收：`scripts/acceptance_phase4.py` → `PHASE_4_ACCEPTANCE_OK`
- Phase 4A：`270d600`（DrawingSpec JSON Schema + ISO 比例/布局编译器）

## 2. 已实现工具

| MCP 工具 | bridge 方法 | 输入 | 返回（信封 `data`） |
|---|---|---|---|
| `drawing_create` | `drawing.create` | `spec`（DrawingSpec）、`document?`、`dry_run?` | page、views、selected_scale、scale_source、dimensioning、dimensions_applied、features_uncovered、output |
| `drawing_export` | `drawing.export` | `page`、`format`、`path`、`document?`、`overwrite?` | page、format、path、bytes、warnings |
| `drawing_inspect` | `drawing.inspect` | `page?`、`document?` | document、pages[]（views/dimensions/output/last_export） |

内部 bridge 方法 `drawing.geometry` 仅供 MCP 编译器读取源对象 bbox（零件或装配成员并集），
不是公开 MCP 工具；TechDraw 投影边名（`EdgeN`）不作为公开输入。

## 3. 关键实现

### 3.1 Schema 与编译器（纯 Python）

- `docs/schemas/drawing_spec.json`：`source`、`template`（A4/A3 横竖）、`views`（front/top/right/
  left/rear/bottom/isometric + auto/`x,y` 位置）、`scale`（auto 或 ISO 5455 枚举）、`dimensions`
  （auto/none/explicit）、`output`（pdf/svg/dxf + path）。
- `drawing_scale.py`：A4/A3 可绘制区域、按视图数分网格；在单元内选择能容纳投影尺寸的最大 ISO 比例；
  无可用比例时返回 `DRAWING_SCALE_OVERFLOW`，不静默 1:1。
- `drawing_plan.py`：校验、视图方向/标签/去重、auto 布局、显式位置、输出扩展名校验、
  bridge payload 与 summary。

### 3.2 TechDraw bridge

- `drawing.geometry`：解析 source（Body/Part/Assembly），计算 shape bbox 与成员/特征列表。
- `drawing.create`：创建 `TechDraw::DrawPage` + `DrawSVGTemplate` + `DrawViewPart`；设置
  `Direction`/`XDirection`/`X`/`Y`/`Scale`，`Source` 支持单零件或装配成员列表。
- GUI 模式：等待 TechDraw 异步投影（`FreeCADGui.updateGui` + `_visible_edges`），对每个视图的
  最长可见边创建 `DrawViewDimension(Type="Distance")`；输出 `dimensioning="partial"`、
  `dimensions_applied`（如 `front_length`、`top_length`、`right_length`）。
- Headless：页面/视图对象可创建，但投影为 0 边；尺寸附 `DIMENSIONING_REQUIRES_GUI`，
  DXF 附 `VIEW_GEOMETRY_UNAVAILABLE`。
- 页面元数据：`MCPOutput`、`MCPSource`、`MCPScale`、`MCPDimensioning`、
  `MCPDimensionsApplied`、`MCPLastExport`。

### 3.3 导出策略

| 格式 | headless | GUI（含 offscreen） |
|---|---|---|
| PDF | `GUI_REQUIRED`（-32007），不写空文件 | `TechDrawGui.exportPageAsPdf` |
| SVG | `GUI_REQUIRED` | `TechDrawGui.exportPageAsSvg` |
| DXF | `TechDraw.writeDXFPage`，可用；无投影边时警告 | `TechDraw.writeDXFPage`，含模型边 |

## 4. 验收命令与结果

```powershell
cd D:\cline桌面端\FreeCAD-AI-MCP-Server
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe scripts\acceptance_phase4.py
```

`acceptance_phase4.py` 两个 pass：

1. **headless MCP**：`model_create` 100×60×12 板 → `drawing_create`（3 视图，auto 比例）→
   page=`Plate_Drawing`、3 views、scale `1:1`、dimensioning `none`；PDF 导出返回 `GUI_REQUIRED`；
   DXF 5222 bytes + `VIEW_GEOMETRY_UNAVAILABLE`；`drawing_inspect` 3 views。
2. **GUI/offscreen MCP**：同样零件 + 3 视图 auto 尺寸；views 均有投影边；dimensioning `partial`，
   `dimensions_applied=["front_length","top_length","right_length"]`；PDF **243450 bytes**（`%PDF`）、
   SVG **45932 bytes**、DXF **13385 bytes**；`drawing_inspect` 返回 3 views / 3 dimensions /
   `last_export.exists=true`。

另做 assembly-as-source 冒烟：`Assembly::AssemblyObject` 的成员 shape 并集参与 bbox，3 视图
分别投影 7/8/7 条边并施加 3 个尺寸。

## 5. 已知限制

- **尺寸是 best-effort**：每个视图只对最长可见边施加一个 Distance 尺寸；不实现完整标注、链式尺寸、
  孔径/圆角/公差/GD&T。始终返回 `dimensioning="partial"`，不伪造 `complete`。
- **PDF/SVG 需要 GUI 后端**：headless 只给 `GUI_REQUIRED`；验收使用 `freecad.exe` +
  `QT_QPA_PLATFORM=offscreen`，非 GUI 自动点击。
- **headless 视图无投影**：DXF 只有模板/边框，附 `VIEW_GEOMETRY_UNAVAILABLE`；不要把它当作有效工程图。
- A3 portrait 使用本机可用的 `A3_Portrait_CN_CLIP.svg` fallback；模板选择按 `_TEMPLATE_CANDIDATES`
  顺序取第一个存在的文件。
- `explicit` 目前与 `auto` 一样走 best-effort，尚未解析显式尺寸请求列表。
- 源对象必须是有效 shape；`App::Part` 等无聚合 shape 的容器不作为 drawing source。

## 6. 下一步

1. **Phase 5**：`examples/`（建模/装配/出图三条完整调用示例）、一条命令启动、干净环境
   15 分钟验收、包安装与 bridge addon 文档。
2. 可选 Phase 3.5：原生 Assembly joint spike（movement assertion 后启用）。
3. 后续增强：显式尺寸列表、孔径/圆角标注、多页/多图纸、GUI bridge 一键启动。
