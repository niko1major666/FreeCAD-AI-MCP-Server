# Phase 15 Report — SVG 矢量图纸导入

日期：2026-12-02
阶段：Phase 15
基础：Phase 14 多轮廓 / 逐轮廓高度
目标：把非 DXF 的矢量图纸纳入同一条“图纸 → 参数化 3D”管线。

## 1. 结论

Phase 15 完成：

- `drawing_analyze` / `drawing_import` 自动识别 `.dxf` 与 `.svg`；
- SVG `Path` / 矩形 / 圆 / 多边形由 `svgelements` 解析；
- SVG 96 dpi 视口坐标自动换算为 mm；
- 闭合轮廓 → 复用 DXF 的 loop 链接、Profile 分类、多 Body、逐轮廓高度；
- 开放路径（尺寸线、中心线等）忽略并给出 `VECTOR_OPEN_CONTOUR_IGNORED` 警告；
- Bezier 曲线以 12 段线近似，并给出 `SVG_CURVES_TESSELLATED` 警告；
- 全圆 SVG Arc 转成真实 `circle` geometry；
- PDF 明确返回 `PDF_IMPORT_NOT_IMPLEMENTED`，作为 Phase 16 目标。

## 2. 新增

| 文件 | 作用 |
|---|---|
| `src/freecad_ai_mcp/svg_import.py` | SVG 解析 → Segment/Loop → Profile |
| `examples/svg/plate_with_hole.svg` | 100×60 mm + Ø10 孔示例 |
| `tests/test_svg_import.py` | SVG 解析/工具/PDF 负路径测试 |
| `scripts/acceptance_phase15.py` | 真实 MCP + FreeCAD 验收 |

依赖：`svgelements>=1.9`，通过 `.[vector]` 或 `.[dev]` 安装。

## 3. 验收

`drawing_import` 对 `examples/svg/plate_with_hole.svg`：

- 单位 mm，bbox ≈ 100×60；
- 1 个外轮廓 + 1 个圆孔；
- 10 mm 拉伸，体积 59214.601837 mm³；
- Body `valid=true`、`solids=1`；
- `PHASE_15_ACCEPTANCE_OK`。

全量测试：`252 passed`。

## 4. 限制

- SVG 解析基于 96 dpi 物理尺寸；无 viewBox/物理单位的 SVG 需用 `scale` 校准。
- Bezier 是折线近似，不保留解析曲线。
- SVG 图层/id 过滤尚未实现；传入 `layer` 会明确返回 `SVG_LAYER_UNSUPPORTED`。
- 仍不支持 PDF、扫描图、多视图重建。
- 多 Body 创建仍非事务性。

## 5. 下一步

1. PDF 矢量路径导入（Phase 16）；
2. SVG 元素 id/图层过滤；
3. PDF/SVG 的文字/尺寸过滤策略与校准流程；
4. 图片/扫描件 OCR + 视觉辅助（人工确认）；
5. 多视图重建研究。
