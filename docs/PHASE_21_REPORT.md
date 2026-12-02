# Phase 21 Report — 线稿断线修复

日期：2026-12-02
阶段：Phase 21
基础：Phase 20 位图线稿模式
目标：扫描线稿经常出现断线/缺口；通过可控闭运算恢复闭合外框，不引入 OCR。

## 1. 结论

Phase 21 完成：

- `analyze_image(..., mode="line", gap_close=N)`；
- `gap_close` 为像素半径，实际核大小 `2*N+1`；
- 默认 `gap_close=1`（3×3），最大 50；
- 闭运算后仍使用 `RETR_TREE` + 偶深度外边界；
- 断开的矩形外框 + 圆孔可恢复为一个 Profile + 一个 Hole；
- 新增 `IMAGE_GAP_CLOSE_INVALID`。

## 2. API

```text
drawing_analyze(path="scan.png", pixels_per_mm=10, mode="line", gap_close=6)
drawing_import(path="scan.png", pixels_per_mm=10, mode="line", gap_close=6, height=10)
```

`gap_close` 过大会填掉小孔；建议从 2–6 开始逐步增大并先 `dry_run`。

## 3. 验收

- 单元测试：12 px 缺口、2 px 线宽、10 px/mm；`gap_close=6` 恢复 10.2×6 mm 外框 + 1 个孔；
- `scripts/acceptance_phase21.py` → `PHASE_21_ACCEPTANCE_OK`；
- 体积约 567.6 mm³；
- 全量测试：`263 passed`。

## 4. 限制

- 闭运算会改变轮廓（外框约外扩 0.2 mm）；不是精确几何修复。
- `gap_close` 过大可能填掉小孔/细槽。
- 仍不识别尺寸/文字/OCR，`pixels_per_mm` 必须手工提供。
- 仅单视图；多 Body 非事务。

## 5. 下一步

1. 自适应 `gap_close` / 孔保护；
2. OCR 尺寸标注 + 自动比例；
3. PDF 多页批处理；
4. 双面拉伸/拔模/多视图重建；
5. 推送并准备 v0.4.0。
