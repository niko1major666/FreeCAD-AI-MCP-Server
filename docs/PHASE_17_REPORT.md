# Phase 17 Report — PDF/SVG 噪声过滤

日期：2026-12-02
阶段：Phase 17
基础：Phase 16 PDF 矢量导入
目标：真实图纸中通常混有图框、尺寸线、不同颜色/线宽；先提供确定性过滤，减少错误轮廓。

## 1. 结论

Phase 17 完成：

- PDF：按 `color`（6 位 hex）过滤矢量 drawing；
- PDF：按 `min_width` / `max_width` 过滤线宽；
- SVG：`layer` 参数按 path `id` 过滤；
- 过滤后无几何时返回结构化错误：
  - `PDF_NO_MATCHING_GEOMETRY`
  - `SVG_LAYER_NOT_FOUND`
- `PDF_DRAWINGS_FILTERED` 警告会报告被忽略的 drawing 数；
- 上述参数同时适用于 `drawing_analyze` 和 `drawing_import`。

## 2. API

```text
drawing_analyze(path="drawing.pdf", color="000000", min_width=0.5)
drawing_import(path="drawing.pdf", color="000000", min_width=0.5, height=10)

drawing_analyze(path="drawing.svg", layer="outline")
```

## 3. 验收

- PDF 测试：黑色外框 + 灰色内框，`color="000000"` 只保留外框；
- PDF 测试：不存在的颜色返回 `PDF_NO_MATCHING_GEOMETRY`；
- SVG 测试：按 `id="outline"` 只取外框，孔被过滤；
- SVG 测试：不存在的 id 返回 `SVG_LAYER_NOT_FOUND`；
- Phase 16 PDF 真实 FreeCAD 验收继续通过。

全量测试：`257 passed`。

## 4. 限制

- PDF 颜色以 `drawing.color` / `fill` 为准；复杂透明度/渐变可能无法精确匹配。
- PDF 线宽以 PyMuPDF drawing width 为准；某些 CAD 导出线宽为 0 或统一宽度。
- SVG `layer` 目前匹配 path id，不解析真正的图层/组继承。
- 过滤是“先过滤图元再闭合”，过度过滤可能移除孔或外轮廓，应先 `dry_run`。
- 多 Body 非事务。

## 5. 下一步

1. PDF 裁剪框/区域过滤与多页批处理；
2. SVG group/layer 继承与颜色过滤；
3. 扫描件 OCR + 视觉辅助（人工确认）；
4. 多视图重建研究；
5. v0.4.0 发布准备。
