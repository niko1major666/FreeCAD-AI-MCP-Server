# Phase 14 Report — 每个 DXF 轮廓独立高度

日期：2026-12-02
阶段：Phase 14
基础：Phase 13 多外轮廓 / 多 Body
目标：一张 DXF 中不同零件可以指定不同板厚，继续向真实图纸导入靠近。

## 1. 结论

Phase 14 完成：

- `drawing_import(heights=[h1, h2, ...])` 为每个选中的 profile 指定独立拉伸高度；
- `heights` 数量必须与选中 profile 数一致，否则返回 `DXF_HEIGHTS_MISMATCH`；
- 每个高度独立校验 `(0, 100000] mm`；
- 不传 `heights` 时仍使用统一 `height`，保持 Phase 13 兼容；
- dry_run 返回的 `feature_specs[].parameters.height` 已是逐轮廓值；
- 多 Body 创建仍使用同一 document，名称 `_01/_02` 后缀。

## 2. API

```text
drawing_import(
  path="two_parts.dxf",
  profiles="all",
  heights=[10, 5]
)
```

- `profiles="all"`：所有独立外轮廓；
- `profiles="first"`：只取第一个；
- `heights=None`：全部使用 `height`；
- `heights=[...]`：按 `drawing_analyze.profiles[]` 顺序对齐。

## 3. 验收

`scripts/acceptance_phase13.py` 扩展了 Phase 14 检查：

- 同一 DXF：100×60 板 + Ø10 孔、40×20 小件 + Ø6 孔；
- `heights=[10, 5]`；
- 两个 Body：
  - `height_parts_01`：z span=10，volume=59214.601837 mm³
  - `height_parts_02`：z span=5，volume=3858.628330 mm³
- 输出 `PHASE_14_HEIGHTS_OK`，整体 `PHASE_13_ACCEPTANCE_OK`。

全量测试：`248 passed`。

## 4. 限制

- `heights` 是位置对齐的数组；profile 顺序由 `drawing_analyze.profiles[]` 决定。
- 仍只支持单视图、无嵌套岛、无 spline/ellipse/hatch。
- 多 Body 创建仍非事务性。
- 尚未实现按图层自动映射高度；可在调用前用 `drawing_analyze` 的 layer 信息决定数组。

## 5. 下一步

1. `height_by_layer` / 命名 profile 映射，减少位置数组依赖；
2. 双侧拉伸、拔模/taper；
3. PDF/SVG 矢量路径导入；
4. OCR/视觉辅助与多视图重建研究。
