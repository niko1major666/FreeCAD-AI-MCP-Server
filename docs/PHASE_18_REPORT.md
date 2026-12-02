# Phase 18 Report — PDF 裁剪区域

日期：2026-12-02
阶段：Phase 18
基础：Phase 17 PDF/SVG 过滤
目标：从包含多个零件/图框的 PDF 页面中，只导入指定区域。

## 1. 结论

Phase 18 完成：

- `drawing_analyze` / `drawing_import` 新增 `clip=[xmin,ymin,xmax,ymax]`（mm）；
- 只保留 **完全位于裁剪框内** 的 PDF drawing；
- 返回 `PDF_CLIPPED` / `PDF_CLIP_FILTERED` 警告；
- 裁剪框内没有完整图元返回 `PDF_NO_CLIP_GEOMETRY`；
- 非法裁剪框返回 `PDF_CLIP_INVALID`。

## 2. API

```text
drawing_analyze(path="multi_part.pdf", page=1, clip=[0, 0, 50, 60])
drawing_import(path="multi_part.pdf", page=1, clip=[0, 0, 50, 60], height=10)
```

## 3. 验收

- 页面含两个独立矩形，`clip=[0,0,50,60]` 只保留第一个（40×30 mm）；
- 裁剪到空白区域返回 `PDF_NO_CLIP_GEOMETRY`；
- Phase 16 PDF 验收继续通过。

全量测试：`261 passed`。

## 4. 限制

- 目前是 **按 drawing 整体 containment** 裁剪，不做几何裁切；跨越裁剪框的图元会被排除。
- 裁剪坐标是最终 mm 坐标（y 向上）。
- 多页批处理尚未实现。
- 多 Body 非事务。

## 5. 下一步

1. PDF 多页批处理 / 页面列表；
2. 扫描位图剪影导入（Phase 19）；
3. 线稿 OCR/视觉辅助与多视图研究。
