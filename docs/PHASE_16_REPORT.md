# Phase 16 Report — PDF 矢量图纸导入

日期：2026-12-02
阶段：Phase 16
基础：Phase 15 SVG 矢量导入
目标：支持 CAD 导出的矢量 PDF，单页 → 参数化 3D；扫描件明确拒绝。

## 1. 结论

Phase 16 完成：

- `drawing_analyze` / `drawing_import` 自动识别 `.pdf`；
- 使用 PyMuPDF `page.get_drawings()` 读取矢量图元；
- 支持 LINE、矩形、cubic Bezier、quad；
- PDF 点 (1/72 inch) 自动换算为 mm，y 轴翻转为工程坐标；
- 多轮廓 / 多孔 / 逐轮廓高度复用现有管线；
- 开放装饰线忽略；Bezier 折线化并警告；
- 扫描/无矢量页面返回 `PDF_NO_VECTOR_GEOMETRY`；
- 支持 `page`（1-based）与 `min_area` 过滤。

## 2. 使用

```text
drawing_analyze(
  path="drawing.pdf",
  page=1,
  scale=1.0,
  min_area=0.5
)

drawing_import(
  path="drawing.pdf",
  page=1,
  height=10,
  dry_run=true
)
```

`scale` 用于校准 PDF 的实际比例；默认按 72 dpi points 换算为 mm。

## 3. 验收

`scripts/acceptance_phase16.py`：

- 生成 100×60 mm 矢量 PDF + Ø10 圆孔；
- `drawing_analyze` → bbox 100×60、hole_count=1；
- `drawing_import` → Body `valid=true`、`solids=1`；
- volume 59214.601837 mm³；
- 输出 `PHASE_16_ACCEPTANCE_OK`。

全量测试：`255 passed`。

## 4. 限制

- 仅矢量 PDF；扫描件/图片不处理。
- 仅单页；多页需逐页调用或后续批量 API。
- PAGE 中的文字、尺寸线、图框等可能被当作开放路径忽略，也可能形成额外闭合轮廓；
  建议配合 `min_area`、页面裁剪或后续 PDF 图层/颜色过滤。
- Bezier 是折线近似，不是解析曲线。
- PDF 比例无单位元数据；需要 `scale` 或已知尺寸校准。
- 多 Body 创建仍非事务性。

## 5. 下一步

1. PDF 颜色/线宽/裁剪框过滤，减少图框与标注噪声；
2. PDF 多页批处理与页面选择 UX；
3. 扫描件 OCR + 视觉辅助（人工确认）；
4. 多视图重建研究；
5. 准备 v0.4.0 发布。
