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
- `dimensions: "auto"`：GUI 下每个视图对最长 `Part::GeomLine` 施加 Distance，并对所有投影圆
  （`getEdgeByIndex` 的 `Part::GeomCircle`）施加 Diameter；返回 `"dimensioning": "partial"`、
  `dimensions_applied`、`dimensions_detail` 与 `features_uncovered`。
- `dimensions: "explicit"`：必须提供 `dimension_requests`：
  ```json
  [
    {"view": "front", "kind": "length"},
    {"view": "front", "kind": "width"},
    {"view": "top", "kind": "diameter", "all": true}
  ]
  ```
  `kind`：`longest`/`length`（最长线边）、`width`（最短线边）、`diameter`/`radius`（投影圆）、
  `chain`（按唯一线边长度逐个施加 Distance）。`view` 接受视图 type 或 label。
- 禁止声称 `"dimensioning": "complete"`；Phase 10 最多返回 `"partial"`。
- GUI 下通过 `getEdgeByIndex`（不是只含轮廓的 `getVisibleEdges`）读取孔圆；headless 不伪造尺寸，
  附 `DIMENSIONING_REQUIRES_GUI`。

## 4.1 多页

每次 `drawing_create` 生成独立页面（同名自动加后缀）；`drawing_inspect` 返回文档内全部页面，
`drawing_export` 按 page Name 逐页导出。多页共享同一 source，模板/视图/尺寸可分别声明。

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
  "dimensions_applied": ["front_length", "front_width", "top_diameter_4"],
  "dimensions_detail": [
    {"view": "front", "kind": "distance", "label": "front_length", "text": "100.0 mm"}
  ],
  "features_uncovered": ["all_model_features"],
  "output": {"format": "pdf", "path": "D:\\models\\mounting_plate.pdf", "bytes": 123456},
  "warnings": ["DRAWING_DIMENSIONS_PARTIAL"],
  "next_actions": ["drawing_export", "drawing_inspect"]
}
```

## 6. Headless/GUI 约束

- TechDraw 页面的创建在 headless 下可用；部分 FreeCAD 版本的 PDF 导出依赖 GUI 的 Qt 场景。
- bridge 必须检测并返回明确错误（`GUI_REQUIRED`），不得静默生成空文件。
- Phase 4 的验收允许在 GUI 模式下完成 PDF 导出，但 headless 必须给出可操作的提示。

实现：headless 可创建页面/对象并导出 DXF（视图投影为 0 边时附 `VIEW_GEOMETRY_UNAVAILABLE`）；
PDF/SVG 在 headless 返回 `GUI_REQUIRED`。offscreen GUI 验收（`freecad.exe` +
`QT_QPA_PLATFORM=offscreen`）已生成可打开的 PDF/SVG。
