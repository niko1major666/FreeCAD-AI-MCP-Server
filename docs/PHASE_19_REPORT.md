# Phase 19 Report — 位图剪影导入

日期：2026-12-02
阶段：Phase 19
基础：Phase 18 PDF 裁剪
目标：让高对比度位图/扫描剪影也能走同一条 Profile → 3D 管线，同时明确线稿/OCR 的边界。

## 1. 结论

Phase 19 完成：

- 支持 PNG/JPG/JPEG/BMP/TIF/TIFF/WEBP；
- 必须提供 `pixels_per_mm`，像素 → mm；
- 默认暗色为实体、亮色为背景；可用 `invert=true` 反转；
- OpenCV `RETR_CCOMP` + 多边形简化提取外轮廓/孔；
- 复用 `_classify_profiles`、多 Body、逐轮廓高度、孔；
- 提供 `threshold`、`min_area`、`invert`；
- 明确返回 `IMAGE_SILHOUETTE_MODE` 警告：**当前不支持线稿/OCR**。

## 2. API

```text
drawing_analyze(path="scan.png", pixels_per_mm=10, threshold=200)
drawing_import(path="scan.png", pixels_per_mm=10, height=10, dry_run=true)
```

## 3. 验收

`scripts/acceptance_phase19.py`：

- 生成 120×80 px 黑色矩形 + 白色圆孔；
- 10 px/mm → 外轮廓 10×6 mm，1 个孔；
- `drawing_import` 生成 valid Body、solids=1；
- 体积约 561.8 mm³；
- 输出 `PHASE_19_ACCEPTANCE_OK`。

全量测试：`261 passed`。

## 4. 限制

- 仅剪影/实心区域；工程线稿、尺寸线、文字仍需 PDF/SVG 或 OCR/视觉阶段。
- `pixels_per_mm` 必须已知；当前没有自动标尺/尺寸识别。
- 扫描噪声、细线、低对比度可能导致轮廓偏移或漏孔。
- 曲线由多边形简化，不是解析曲线。
- 多 Body 非事务。

## 5. 下一步

1. 线稿模式：形态学闭合 + 线条中心线/区域分割；
2. OCR 尺寸标注 + `pixels_per_mm` 自动校准；
3. 多视图重建研究；
4. v0.4.0 发布。
