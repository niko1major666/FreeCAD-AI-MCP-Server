# DXF / SVG / PDF / 位图·线稿图纸导入 — Phase 12–21

> 状态：**单视图 2.5D 导入已实现**。目标是把 DXF 中的平面闭合轮廓转换为**可参数化
> 的 PartDesign Body**，而不是一次性“哑实体”。

## 1. 支持范围

Phase 12–21 处理**单视图**、**平面**、**可拉伸**零件，支持 DXF / SVG / 矢量 PDF / 位图剪影 / 白底线稿：

- 一个或多个独立外闭合轮廓；默认每个外轮廓生成一个 Body（`_01`、`_02` 后缀）；
- 0 个或多个内部孔；
- 实体：`LINE`、`ARC`、`CIRCLE`、`LWPOLYLINE`、2D `POLYLINE`；`INSERT` 块引用会展开；
- `LWPOLYLINE` 的 bulge 会转成精确圆弧；
- 单位：`$INSUNITS` 或显式 `units`（mm/cm/m/in/ft）；
- 可选图层过滤、比例因子、端点闭合容差；
- SVG：96dpi 视口换算 mm，Bezier 折线化；PDF：单页矢量图元，72dpi points 换算 mm，
  需 `scale` 校准；扫描件返回 `PDF_NO_VECTOR_GEOMETRY`；
- 位图：PNG/JPG/TIFF/WEBP，必须 `pixels_per_mm`，阈值/invert/min_area；
  `mode="silhouette"` 实心剪影，`mode="line"` 白底黑线（外轮廓/孔），
  `gap_close` 修复断线；不含 OCR/尺寸识别。

暂不支持：

- 嵌套岛（孔中孔，返回 `DXF_NESTED_ISLANDS`）；
- 3D DXF、曲面、spline/ellipse/hatch；
- 多视图自动重建完整 3D；
- 扫描 PDF/图片的自动 OCR。

## 2. 工作流

先分析，不写入 FreeCAD：

```text
drawing_analyze(path="D:\\drawings\\plate.dxf", units="auto")
  -> units / bbox / profiles / holes / layers / warnings / preview_svg

drawing_analyze(path="D:\\drawings\\plate.svg")
  -> SVG 96dpi 坐标换算为 mm，开放路径忽略

drawing_analyze(path="D:\\drawings\\plate.pdf", page=1, min_area=0.5)
  -> 单页矢量 PDF，开放/小轮廓忽略

drawing_analyze(path="D:\\drawings\\plate.pdf", page=1, color="000000", min_width=0.5)
  -> 只保留黑色、线宽 >=0.5 的矢量路径

drawing_analyze(path="D:\\drawings\\multi.pdf", page=1, clip=[0, 0, 50, 60])
  -> 只导入裁剪框内完整 drawing（mm）

drawing_analyze(path="D:\\drawings\\plate.svg", layer="outline")
  -> 按 path id 选取外轮廓

drawing_analyze(path="D:\\drawings\\scan.png", pixels_per_mm=10, threshold=200)
  -> 位图剪影；必须提供 px/mm

drawing_analyze(path="D:\\drawings\\line.png", pixels_per_mm=10, mode="line", gap_close=6)
  -> 白底黑线轮廓；gap_close 修复断线；不识别尺寸/OCR
```

确认后导入：

```text
drawing_import(
  path="D:\\drawings\\plate.dxf",
  height=10,
  units="auto",
  layer="OUTLINE",
  profiles="all",          # all = 每个外轮廓一个 Body；first = 只取第一个
  heights=None,            # 可选：按 profiles[] 顺序指定独立高度
  dry_run=true
)
  -> feature_specs + plans + payloads（不创建对象）
```

确认 payload 后关闭 `dry_run`，工具会调用现有 `model.create`：

```text
drawing_import(..., dry_run=false)
  -> PartDesign Body + model_inspect
```

## 3. 生成的 FeatureSpec

- `dxf_profile`：外轮廓，`line` / `arc` 或 `circle`；
- `dxf_holes`：所有内孔；
- `operations`: 先 `pad`，再用 `through_all` 的 `pocket` 切孔；
- `parameters.length/width`：外轮廓 bbox 尺寸；
- `parameters.height`：统一 `height` 或 `heights[]` 中对应值；
- 坐标保留 DXF 原始坐标（按单位换算为 mm）。

导入后的 Body 可继续：

- `model_inspect` / `model_modify`（参数修改）；
- `assembly_create` / `assembly_solve`；
- `drawing_create` / `drawing_export`。

## 4. 错误码

| 错误码 | 含义 | 修复 |
|---|---|---|
| `DXF_NOT_FOUND` | 文件不存在 | 使用绝对路径 |
| `DXF_EXTENSION` | 不是 `.dxf` | 只接受 DXF |
| `DXF_DEPENDENCY_MISSING` | 未安装 `ezdxf` | `pip install -e ".[dxf]"` |
| `DXF_PARSE_FAILED` | DXF 无法解析 | 用 CAD 重新导出 ASCII DXF |
| `DXF_OPEN_PROFILE` | 轮廓开口 | 闭合轮廓或增大 `tolerance` |
| `DXF_ORPHAN_HOLE` | 孔无法归属任何外轮廓 | 检查重叠/嵌套轮廓，或用 `layer` 隔离 |
| `DXF_HEIGHTS_MISMATCH` | `heights` 数量与选中 profile 不一致 | 传入与 `profiles[]` 数量相同的数组 |
| `SVG_DEPENDENCY_MISSING` | 未安装 `svgelements` | `pip install -e ".[vector]"` |
| `SVG_NO_CLOSED_PROFILE` | SVG 没有闭合轮廓 | 闭合路径或使用 Polygon/Rect/Circle |
| `SVG_LAYER_NOT_FOUND` | 没有匹配的 SVG path id | 使用实际 id 或移除 `layer` |
| `PDF_NO_MATCHING_GEOMETRY` | 颜色/线宽过滤后无图元 | 放宽 color/min_width 或移除过滤 |
| `PDF_COLOR_INVALID` | 颜色不是 6 位 hex | 使用例如 `000000` |
| `PDF_DEPENDENCY_MISSING` | 未安装 `pymupdf` | `pip install -e ".[vector]"` |
| `PDF_NO_VECTOR_GEOMETRY` | 扫描/无矢量页面 | 使用矢量 PDF 或 OCR/视觉方案 |
| `PDF_PAGE_NOT_FOUND` | 页码越界 | 使用 1-based 有效页码 |
| `PDF_NO_CLOSED_PROFILE` | 没有闭合矢量轮廓 | 检查页面、`min_area` 或导出干净 PDF |
| `PDF_NO_CLIP_GEOMETRY` | 裁剪框内没有完整图元 | 扩大 clip 或移除 clip |
| `PDF_CLIP_INVALID` | 裁剪框格式/顺序错误 | 传入 `[xmin,ymin,xmax,ymax]`，且 x/y 递增 |
| `IMAGE_PIXELS_PER_MM_INVALID` | 位图缺少比例 | 提供 pixels_per_mm |
| `IMAGE_MODE_INVALID` | mode 不是 silhouette/line | 使用 `mode="silhouette"` 或 `"line"` |
| `IMAGE_GAP_CLOSE_INVALID` | gap_close 超出 0..50 | 使用较小像素半径，先 2–6 |
| `IMAGE_NO_CONTOUR` | 没有可用剪影轮廓 | 提高对比度、调 threshold/invert 或用矢量图 |
| `DXF_NESTED_ISLANDS` | 孔中孔 | 拆分零件或移除岛 |
| `DXF_LAYER_NOT_FOUND` | 指定图层不存在 | 使用返回的 `layers` |
| `DXF_NO_CLOSED_PROFILE` | 没有可用闭合几何 | 检查图层/实体类型 |
| `WIRE_NOT_CLOSED` | 生成的 line/arc 草图未闭合 | 检查端点或 loop id |

## 5. 限制与下一步

Phase 12–21 已覆盖 DXF、SVG、矢量 PDF、位图剪影/线稿的单视图 2.5D 导入，但仍不是完整多视图重建：

- 仅单视图；线稿模式只提取外轮廓，gap_close 是闭运算修复，可能改变轮廓；
- 不识别尺寸/文字/OCR，比例仍需手工给出；
- 多外轮廓已支持，但重叠/嵌套岛仍受限；
- SVG/PDF Bezier 折线化，PDF 裁剪按 drawing 整体 containment；
- 多 Body 创建非事务性。

下一步：OCR 尺寸标注与自动比例、自适应断线修复/孔保护、PDF 多页批处理、双面拉伸/拔模、多视图重建研究，最后切 v0.4.0。
