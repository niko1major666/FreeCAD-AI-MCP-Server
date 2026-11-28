# Phase 10 Report — 显式尺寸与多页出图

## 1. 结论

Phase 10 完成：TechDraw 出图现在支持 **线性尺寸（总长/宽）**、**孔径/半径尺寸**、**链式线边尺寸**
与 **多页图纸**。关键修复是使用 `view.getEdgeByIndex()` 读取全部投影边；`getVisibleEdges()` 只返回
外轮廓，孔圆必须用前者。GUI/offscreen 下对双孔板成功施加 100/12/8.5 mm 尺寸并导出 PDF。

- 测试：`python -m pytest` → **232 passed**
- Phase 10 验收：`scripts/acceptance_phase10.py` → `PHASE_10_ACCEPTANCE_OK`
- Phase 4 回归：`PHASE_4_ACCEPTANCE_OK`（auto 尺寸路径仍工作）

## 2. Schema / 编译

- `DrawingSpec` 新增 `dimension_requests`：
  ```json
  [
    {"view": "front", "kind": "length"},
    {"view": "front", "kind": "width"},
    {"view": "top", "kind": "diameter", "all": true}
  ]
  ```
- `kind`：`longest`/`length`（最长线边）、`width`（最短线边）、`diameter`/`radius`（投影圆）、
  `chain`（按唯一线边长度逐个 Distance）。
- `dimensions="explicit"` 必须带 `dimension_requests`；view 可写 type 或 label。
- 错误：`DRAWING_DIMENSION_REQUEST_INVALID`、`DRAWING_DIMENSION_VIEW_UNKNOWN`；
  非 explicit 下提供 requests 会附 `DRAWING_DIMENSION_REQUESTS_IGNORED`。

## 3. Bridge 尺寸实现

- `auto`：每个视图最长 `Part::GeomLine` Distance + 所有 `Part::GeomCircle` Diameter。
- `explicit`：按请求匹配 view/kind，支持 `all`；返回 `dimensions_applied` 与
  `dimensions_detail[{view,kind,label,text}]`。
- 通过 `page.addView(dim)` + `dim.References2D=[(view, f"Edge{index}")]`；
  `Distance` / `Diameter` / `Radius` 均由 TechDraw 计算实际文本。
- `dimensioning` 始终 `"partial"`；headless 返回 `DIMENSIONING_REQUIRES_GUI`，不伪造。
- 多页：每次 `drawing_create` 创建独立 page；`drawing_inspect` 列出全部；`drawing_export` 按页逐页导出。

## 4. 验收证据

`acceptance_phase10.py`（GUI/offscreen + 真实 MCP stdio）：

| 检查 | 结果 |
|---|---|
| 双孔板 100×60×12 | volume 70638.119585 |
| explicit requests front length/width + top diameter | `dimensioning="partial"`；applied=`front_length, front_width, top_diameter_4, top_diameter_5` |
| dimensions_detail 文本 | `100.0 mm`、`12.0 mm`、`8.5 mm` |
| PDF 导出 | 259125 bytes，`%PDF` |
| A4 portrait 第二页 | page name 不同；dimensions=none；DXF 6020 bytes |
| `drawing_inspect` | 两个页面均可见 |
| 未知 view | `DRAWING_DIMENSION_VIEW_UNKNOWN` |

## 5. 已知限制

- `chain` 是“按唯一线边长度逐个施加 Distance”，不是完整基准/链式标注系统；不生成尺寸链约束。
- `diameter`/`radius` 只作用于当前视图的投影圆边；需要 GUI 投影；不支持孔标注引线/孔表。
- `dimensions` 仍只返回 `partial`；不会声称完整覆盖。
- 多页需要多次 `drawing_create`，没有单次调用生成多页 PDF 的 schema；每页独立导出。
- A3 portrait 使用本机可用模板 fallback；不同 FreeCAD 版本的模板名可能不同。

## 6. 下一步

1. 发布工程：wheel/sdist、CI 矩阵、版本化。
2. 尺寸链/基准、孔标注、多页 PDF 合并。
3. 最终全链路审计与仓库清理。
