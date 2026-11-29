# Changelog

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
