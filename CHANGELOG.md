# Changelog

## Unreleased — Phase 13/14

- **DXF 多外轮廓 / 多 Body**：`drawing_import(profiles="all")` 为每个独立外轮廓创建一个
  PartDesign Body；名称自动 `_01`/`_02`；`profiles="first"` 保持单 Body 兼容。
- **逐轮廓高度**：`drawing_import(heights=[h1,h2,...])` 为每个选中 profile 指定独立拉伸高度；
  数量不匹配返回 `DXF_HEIGHTS_MISMATCH`。
- `drawing_analyze` 返回 `profile_count` / `profiles[]`；每个 profile 独立分配孔。
- 新增 `scripts/acceptance_phase13.py`：两个零件同图导入，体积
  59214.601837 / 7717.256661 mm³；`heights=[10,5]` 时第二个为 3858.628330 mm³。
- 全量测试：248 passed。
- 仍限制：单视图、无嵌套岛、无 spline/ellipse/hatch、多 Body 非事务。

## 0.3.0 — 2026-12-02

- DXF 图纸导入（单视图 2.5D）：新增 `drawing_analyze` / `drawing_import`；
  `LINE`/`ARC`/`CIRCLE`/`LWPOLYLINE`/2D `POLYLINE` → 闭合轮廓 → FeatureSpec →
  可参数化 PartDesign Body。
- 几何 schema 增加 `line` / `arc`（`start`/`mid`/`end` + `loop`），bridge 自动添加
  闭合 Coincident 约束；支持精确圆弧、bulge、单位/比例/图层/闭合容差。
- 新增 `docs/drawing_import.md`、`docs://drawing-import`、`drawing_to_3d` Prompt、
  `examples/dxf/plate_with_holes.dxf`、`scripts/acceptance_phase12.py`。
- 验证：`246 passed`；`PHASE_12_ACCEPTANCE_OK`（100×60×10 板 + 2×Ø10 孔，
  volume 58429.203673 mm³；`model_modify(height=20)` 后 116858.407346 mm³）。
- 限制：仅一个外轮廓；不支持多外轮廓、嵌套岛、spline/hatch、多视图和 PDF/图片自动识别。

## 0.2.0 — 2026-11-28

首个公开发布版本，覆盖 Phase 1–10：

- 桥接：headless (`freecadcmd`) 与 GUI (`freecad.exe`) bridge、state file/token、队列化写操作。
- 建模：prismatic（pad/pocket/fillet/chamfer）、revolved、lofted、多孔、boolean
  fuse/common/cut 与链式 boolean；`model_modify` 增量 patch + Body 复用。
- 装配：placement-first；native Assembly `GroundedJoint` + `Fixed` joint
  （fixed/plane_coincident offset=0），movement assertion 通过。
- 出图：TechDraw 页面/三视图/ISO 比例；auto 线性 + 孔径尺寸；explicit
  `dimension_requests`；多页；PDF/SVG（GUI）与 DXF（headless）。
- 可用性：MCP Prompts（model_plate/modify_part/assembly_bracket/drawing_part/demo）、
  `docs://error-codes`、`examples://readme`、`examples://specs`、一键安装/启动脚本。
- 文档：README 快速开始 GIF（`docs/assets/quickstart.gif`）、真实 FreeCAD GUI 录屏
  （`docs/assets/quickstart-gui.gif`，脚本 `scripts/dev/record_freecad_gui_demo.py`）、
  `docs/RELEASE_NOTES_v0.2.0.md`、GitHub Releases 资产。
- 测试：232 passed；Phase 2/3/3.5/4/6/7/8/9/10 验收脚本。

### 已知限制

- FreeCAD 1.0+ / Windows 为主要验证环境；其他平台需调整模板/路径。
- PDF/SVG 需要 GUI backend；headless 仅 DXF。
- 尺寸为 best-effort `partial`；不声称完整出图。
- native 装配仅 fixed/plane offset=0；axial/distance 原生未实现。
- boolean 结果为 `Part::*`，不支持 `model_modify`。

## 0.1.0 — 早期开发

Phase 1–3 placement-first 原型（未单独发布）。
