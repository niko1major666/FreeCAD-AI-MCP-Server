# Changelog

## 0.4.0 — 2026-12-02（Phase 13–21）

> DXF 多轮廓、SVG/PDF 矢量、PDF 裁剪、位图剪影/线稿、线稿断线修复。

- **线稿断线修复**：位图 `mode="line"` 新增 `gap_close`（像素半径，默认 1）；闭运算修复
  不连续外框；过大可能填孔，建议先 `dry_run`。
- **位图线稿模式**：`mode="line"` 提取白底黑线的外轮廓/孔（奇偶 nesting），
  `mode="silhouette"` 保留实心剪影；仍不做 OCR/尺寸识别。
- **位图剪影导入**：PNG/JPG/TIFF/WEBP + `pixels_per_mm`；OpenCV 轮廓 → Profile；
  支持孔、多轮廓、阈值/invert/min_area。
- **PDF 裁剪区域**：`clip=[xmin,ymin,xmax,ymax]` mm；只导入完全位于框内的 drawing；
  `PDF_NO_CLIP_GEOMETRY` / `PDF_CLIP_INVALID`。
- **PDF/SVG 噪声过滤**：PDF `color`/`min_width`/`max_width`；SVG `layer` 按 path id 过滤；
  结构化返回 `PDF_NO_MATCHING_GEOMETRY` / `SVG_LAYER_NOT_FOUND`。
- **PDF 矢量图纸导入**：`drawing_analyze` / `drawing_import` 自动识别 `.pdf`；支持 page、
  scale、min_area；矢量线条/矩形/Bezier 转为闭合轮廓；扫描件返回 `PDF_NO_VECTOR_GEOMETRY`。
- **SVG 矢量图纸导入**：闭合路径转为 Profile，支持多外轮廓、逐轮廓高度、圆孔；开放路径忽略，Bezier 折线化。
- **DXF 多外轮廓 / 多 Body**：`drawing_import(profiles="all")` 为每个独立外轮廓创建一个
  PartDesign Body；名称自动 `_01`/`_02`；`profiles="first"` 保持单 Body 兼容。
- **逐轮廓高度**：`drawing_import(heights=[h1,h2,...])` 为每个选中 profile 指定独立拉伸高度；
  数量不匹配返回 `DXF_HEIGHTS_MISMATCH`。
- `drawing_analyze` 返回 `profile_count` / `profiles[]`；每个 profile 独立分配孔。
- 新增 `scripts/acceptance_phase13.py` / `phase15.py` / `phase16.py` / `phase19.py` / `phase20.py`。
- 全量测试：263 passed。
- 仍限制：单视图、无嵌套岛、无 spline/ellipse/hatch、线稿/OCR/多视图未实现、多 Body 非事务。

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
