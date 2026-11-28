# DrawingSpec — 声明式出图 Schema

> 状态：Phase 4 已实现。纯 Python 编译器完成 schema、ISO 比例、布局与输出校验；
> TechDraw bridge/MCP 工具完成页面、视图、部分尺寸与 PDF/SVG/DXF 导出。
> MCP Resource：`schema://drawing`

## 1. 目标

从零件或装配生成 TechDraw 页面与视图，自动选择 ISO 5455 比例，并按能力返回完整或部分尺寸标注。禁止伪造“完整出图”。

## 2. JSON Schema

完整机器可读版本：[`drawing_spec.json`](./drawing_spec.json)（Draft 2020-12，`$id: schema://drawing`）。结构摘要：

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "schema://drawing",
  "title": "DrawingSpec",
  "type": "object",
  "required": ["source", "template", "views", "output"],
  "additionalProperties": false,
  "properties": {
    "source": {"type": "string"},
    "template": {
      "type": "string",
      "enum": ["A4_landscape", "A4_portrait", "A3_landscape", "A3_portrait"]
    },
    "views": {
      "type": "array",
      "minItems": 1,
      "items": {
        "type": "object",
        "required": ["type"],
        "additionalProperties": false,
        "properties": {
          "type": {"type": "string", "enum": ["front", "top", "right", "left", "rear", "bottom", "isometric"]},
          "position": {"type": "string", "default": "auto"}
        }
      }
    },
    "scale": {"type": "string", "default": "auto"},
    "dimensions": {"type": "string", "enum": ["auto", "none", "explicit"], "default": "auto"},
    "output": {
      "type": "object",
      "required": ["format", "path"],
      "additionalProperties": false,
      "properties": {
        "format": {"type": "string", "enum": ["pdf", "svg", "dxf"]},
        "path": {"type": "string"}
      }
    }
  }
}
```

## 3. ISO 5455 自动比例

`scale: "auto"` 时按以下系列选择：

```text
50:1, 20:1, 10:1, 5:1, 2:1, 1:1, 1:2, 1:5, 1:10, 1:20, 1:50, 1:100
```

算法：

1. 计算源对象包围盒的最大投影尺寸；
2. 计算图纸可绘制区域（扣除标题栏、边距、视图间距）；
3. 选择能完整容纳三视图的最大标准比例；
4. 返回 `selected_scale`、`scale_source: "auto"` 与 `candidates`。

如果包围盒退化或视图布局失败，返回结构化错误，不静默使用 1:1。

实现：`src/freecad_ai_mcp/compiler/drawing_scale.py`。auto 比例在请求视图数决定的网格单元内
选择最大 ISO 比例；显式比例保留并在超出单元时附 `DRAWING_SCALE_OVERFLOW_WARNING`。

## 4. 尺寸标注策略

- `dimensions: "none"`：只出视图。
- `dimensions: "auto"`：
  - 简单零件（轴、板、孔、台阶）：尝试完整标注；
  - 复杂零件：返回 `"dimensioning": "partial"`，列出 `dimensions_applied` 与 `features_uncovered`；
  - 禁止声称 `"dimensioning": "complete"`，除非实际覆盖了所有可标注特征。
- `dimensions: "explicit"`：Phase 4 可接受一个受控的尺寸列表（长度、直径、间距），仍需校验可施加性。

实现：Phase 4 的 `auto` / `explicit` 都是 best-effort。GUI 模式下每个视图对最长可见边施加一个
Distance 尺寸，返回 `dimensioning: "partial"`、`dimensions_applied` 与 `features_uncovered`；
headless 下不伪造尺寸，附 `DIMENSIONING_REQUIRES_GUI`。绝不返回 `"complete"`。

## 5. 返回结构

```json
{
  "ok": true,
  "page": "Page",
  "views": [
    {"type": "front", "label": "Front", "scale": "1:2"},
    {"type": "top", "label": "Top", "scale": "1:2"},
    {"type": "right", "label": "Right", "scale": "1:2"}
  ],
  "selected_scale": "1:2",
  "scale_source": "auto",
  "dimensioning": "partial",
  "dimensions_applied": ["overall_length", "overall_width", "hole_diameter"],
  "features_uncovered": ["fillet_radius"],
  "output": {"format": "pdf", "path": "D:\\models\\mounting_plate.pdf", "bytes": 123456},
  "warnings": ["TechDraw PDF export requires GUI in this FreeCAD build."],
  "next_actions": ["drawing_inspect"]
}
```

## 6. Headless/GUI 约束

- TechDraw 页面的创建在 headless 下可用；部分 FreeCAD 版本的 PDF 导出依赖 GUI 的 Qt 场景。
- bridge 必须检测并返回明确错误（`GUI_REQUIRED`），不得静默生成空文件。
- Phase 4 的验收允许在 GUI 模式下完成 PDF 导出，但 headless 必须给出可操作的提示。

实现：headless 可创建页面/对象并导出 DXF（视图投影为 0 边时附 `VIEW_GEOMETRY_UNAVAILABLE`）；
PDF/SVG 在 headless 返回 `GUI_REQUIRED`。offscreen GUI 验收（`freecad.exe` +
`QT_QPA_PLATFORM=offscreen`）已生成可打开的 PDF/SVG。
