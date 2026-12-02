# Phase 13 Report — DXF 多外轮廓 / 多 Body

日期：2026-12-02
阶段：Phase 13
基础：v0.3.0（Phase 12 单视图单外轮廓）
目标：同一张 DXF 中的多个独立外轮廓自动生成多个可参数化 Body，并向“图纸全自动转 3D”继续推进。

## 1. 结论

Phase 13 完成：

- `drawing_import(profiles="all")`：每个独立外轮廓生成一个 PartDesign Body；
- `profiles="first"`：兼容 Phase 12 的单 Body 行为；
- 多外轮廓按 bbox/面积排序，名称自动加 `_01`、`_02` 后缀；
- 每个 profile 独立分配自己的孔；
- `drawing_analyze` 返回 `profile_count`、`profiles[]`、全局 bbox 和多轮廓 SVG 预览；
- 仍保持“先分析 / dry_run / 确认”的安全流程；
- 旧单轮廓 API/envelope 保持兼容。

## 2. 架构变化

```text
DXF
  → 闭合 loop 链接
  → depth 分类
  → Profile(outer + holes) × N
  → FeatureSpec × N
  → model.create × N（同一 document）
  → 多个 PartDesign Body
```

关键设计：

- 不再把“多个外轮廓”当错误；解析器返回 `Profile[]`。
- 每个 `Profile` 单独嵌套孔，避免孔被分配到错误零件。
- `DxfAnalysis.outer/holes` 保留为第一个 profile 的兼容属性。
- 多 Body 创建前先编译全部 spec；任一编译失败不会写入部分对象。
- 只用 `model.create` 串联创建；每个 Body 仍可 `model_modify`。

## 3. 验收

`scripts/acceptance_phase13.py`：

- 一张 DXF 包含 100×60 板 + Ø10 孔，以及 40×20 小件 + Ø6 孔；
- `drawing_analyze` → `profile_count=2`；
- `drawing_import(profiles="all")` → 两个 Body；
- 体积：
  - `two_parts_01`：59214.601837 mm³
  - `two_parts_02`：7717.256661 mm³
- 两个 Body 都 `valid=true`、`solids=1`；
- `profiles="first"` dry_run 只返回一个 spec；
- 最后输出 `PHASE_13_ACCEPTANCE_OK`。

全量测试：`247 passed`。

## 4. 当前限制

- 仍仅单视图；不做多视图投影重建。
- 仍不支持孔中孔（nested island）、spline/ellipse/hatch、3D DXF。
- 多轮廓没有“按层分组/自动命名”之外的几何约束检查；重叠外轮廓可能产生歧义。
- 多 Body 创建不是事务性的：如果第 N 个 bridge 调用失败，前面已创建的 Body 会保留。
- 高度仍是统一参数；每个 profile 独立高度/拔模尚未实现。

## 5. 下一步

1. 每个 profile 独立高度、双侧拉伸、拔模；
2. 图层/命名/轮廓选择策略；
3. PDF/SVG 矢量路径导入；
4. 图片/扫描件 OCR + 视觉辅助（人工确认）；
5. 多视图重建研究。
