# Phase 20 Report — 位图线稿模式

日期：2026-12-02
阶段：Phase 20
基础：Phase 19 位图剪影
目标：对白底黑线的工程图做确定性轮廓提取，不依赖 OCR/云端视觉。

## 1. 结论

Phase 20 完成：

- `analyze_image(..., mode="line")`；
- 形态学闭运算连接细小断线；
- `RETR_TREE` + 奇偶 nesting 选择每条墨迹的外边界；
- 嵌套 stroke（外框 + 圆孔）自动形成 Profile/Hole；
- 仍复用多 Body、逐轮廓高度；
- 不识别尺寸文字、比例或 OCR；`pixels_per_mm` 必须手工提供。

## 2. API

```text
drawing_analyze(path="line.png", pixels_per_mm=10, mode="line", threshold=200)
drawing_import(path="line.png", pixels_per_mm=10, mode="line", height=10)
```

## 3. 验收

- 单元测试：白底 2px 黑框 + 2px 圆孔，10 px/mm；
  外轮廓 10×6 mm、1 个孔、FeatureSpec 编译通过；
- `scripts/acceptance_phase20.py` → `PHASE_20_ACCEPTANCE_OK`；
- 剪影模式原有验收继续通过；
- 全量测试：`262 passed`。

## 4. 限制

- 线宽会向外偏移约半个 stroke；尺寸精度受扫描线宽影响。
- 断线过多、中心线/尺寸线穿入零件、文字噪点仍可能产生额外轮廓。
- 没有自动比例/OCR；不能读取标注尺寸。
- 曲线由多边形简化，不是解析圆弧。
- 仅单视图；多 Body 非事务。

## 5. 下一步

1. 断线修复与线宽补偿；
2. OCR 尺寸标注 + `pixels_per_mm` 自动校准；
3. PDF 多页批处理；
4. 双面拉伸/拔模/多视图重建；
5. 推送并准备 v0.4.0。
