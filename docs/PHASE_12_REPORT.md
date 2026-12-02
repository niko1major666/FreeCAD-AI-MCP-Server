# Phase 12 Report — DXF 图纸导入（单视图 2.5D）

日期：2026-12-02
阶段：Phase 12
目标：从“结构化 FeatureSpec 建模”向“图纸 → 3D”推进；优先交付**可验证、可参数化**的
DXF 单视图导入，而不是一次性哑实体。

## 1. 结论

Phase 12 完成：

- 新增 `drawing_analyze` / `drawing_import` 两个 MCP 工具；
- DXF 闭合轮廓 → FeatureSpec → 现有 PartDesign 编译器 → 可参数化 Body；
- 支持 `LINE`、`ARC`、`CIRCLE`、`LWPOLYLINE`、2D `POLYLINE`，并展开 `INSERT` 块引用；
- 支持 bulge 圆弧、单位换算、图层过滤、闭合容差、外轮廓/孔识别；
- 支持 `dry_run` 预览，真实导入后仍可 `model_modify`；
- 新增 `line` / `arc` 几何类型，bridge 负责闭合约束；
- Phase 12 验收通过：`PHASE_12_ACCEPTANCE_OK`；
- 全量测试：`246 passed`。

## 2. 架构

```text
DXF
  → ezdxf parser（纯 Python，MCP server 侧）
  → 闭合 loop 识别 + 外轮廓/孔分类
  → FeatureSpec（line/arc/circle）
  → 现有 schema/编译器/feasibility
  → bridge model.create
  → PartDesign Body（可 model_modify）
```

关键设计：

- **不把 DXF 直接塞进 FreeCAD**：先解析、分类、生成声明式 spec，保留现有校验与语义选择器；
- **保留圆弧**：ARC/bulge 转成 `start/mid/end` 三点，bridge 用 `Part.ArcOfCircle` 构建；
- **闭合线框**：同一 sketch 用 `loop` id 区分多个线框，bridge 添加 Coincident 约束；
- **安全失败**：开口轮廓、多个外轮廓、嵌套岛都返回结构化错误，不静默选择。

## 3. 新增文件

| 文件 | 作用 |
|---|---|
| `src/freecad_ai_mcp/dxf_import/parser.py` | DXF 解析、loop 链接、外轮廓/孔分类、SVG 预览 |
| `src/freecad_ai_mcp/dxf_import/feature.py` | Analysis → FeatureSpec |
| `src/freecad_ai_mcp/tools/dxf_tools.py` | `drawing_analyze` / `drawing_import` MCP 工具 |
| `src/freecad_ai_mcp/compiler/wire.py` | 纯 Python line/arc 采样、bbox、闭合校验 |
| `examples/dxf/plate_with_holes.dxf` | 100×60 mm + 2×Ø10 示例 |
| `scripts/acceptance_phase12.py` | 真实 MCP stdio + FreeCAD 验收 |
| `docs/drawing_import.md` | 契约、错误码、限制 |

## 4. 验收结果

示例板：100×60×10 mm，两个 Ø10 通孔。

```text
drawing_analyze
  units=mm, hole_count=2, bbox=[0,100]×[0,60]

drawing_import(dry_run=true)
  feature_spec.parameters = {length:100, width:60, height:10}

drawing_import
  Body valid=true, solids=1, faces=8, volume=58429.203673
  bbox z=[0,10]

model_modify(height=20)
  valid=true, volume=116858.407346, bbox z=[0,20]

open contour
  → DXF_OPEN_PROFILE（结构化错误）

arc slot body
  → valid=true, volume=57214.601837（20×10 矩形 + 两个半圆孔）

PHASE_12_ACCEPTANCE_OK
```

体积核对：

```text
100×60×10 − 2×π×5²×10 = 58429.203673 mm³
```

## 5. 限制

- 仅单视图；多视图自动重建尚未实现；
- 仅一个独立外轮廓；多个外轮廓要求按图层拆分；
- 孔中孔（nested island）不支持；
- 仅 2.5D 拉伸；不支持多高度、拔模、曲面、3D DXF；
- spline/ellipse/hatch/文字/标注会被忽略并提示；
- PDF/图片需要后续矢量/视觉流程，当前只支持 DXF。

## 6. 下一步

1. 多外轮廓/多 Body 选择；
2. 多段高度、双侧拉伸、拔模；
3. PDF/SVG 矢量路径导入；
4. 图片/扫描件的 OCR + 视觉辅助（必须人工确认）；
5. 多视图重建（研究型，不承诺全自动）。
