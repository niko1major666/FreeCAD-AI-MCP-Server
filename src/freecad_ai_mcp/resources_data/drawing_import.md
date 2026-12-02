# DXF 图纸导入 — Phase 12/13/14

> 状态：**单视图 2.5D 导入已实现**。目标是把 DXF 中的平面闭合轮廓转换为**可参数化
> 的 PartDesign Body**，而不是一次性“哑实体”。

## 1. 支持范围

Phase 12/13 处理**单视图**、**平面**、**可拉伸**零件：

- 一个或多个独立外闭合轮廓；默认每个外轮廓生成一个 Body（`_01`、`_02` 后缀）；
- 0 个或多个内部孔；
- 实体：`LINE`、`ARC`、`CIRCLE`、`LWPOLYLINE`、2D `POLYLINE`；`INSERT` 块引用会展开；
- `LWPOLYLINE` 的 bulge 会转成精确圆弧；
- 单位：`$INSUNITS` 或显式 `units`（mm/cm/m/in/ft）；
- 可选图层过滤、比例因子、端点闭合容差。

暂不支持：

- 嵌套岛（孔中孔，返回 `DXF_NESTED_ISLANDS`）；
- 3D DXF、曲面、spline/ellipse/hatch；
- 多视图自动重建完整 3D；
- 扫描 PDF/图片的自动 OCR。

## 2. 工作流

先分析，不写入 FreeCAD：

```text
drawing_analyze(path="D:\\drawings\\plate.dxf", units="auto")
  -> units / bbox / outer / holes / layers / warnings / preview_svg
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
| `DXF_NESTED_ISLANDS` | 孔中孔 | 拆分零件或移除岛 |
| `DXF_LAYER_NOT_FOUND` | 指定图层不存在 | 使用返回的 `layers` |
| `DXF_NO_CLOSED_PROFILE` | 没有可用闭合几何 | 检查图层/实体类型 |
| `WIRE_NOT_CLOSED` | 生成的 line/arc 草图未闭合 | 检查端点或 loop id |

## 5. 限制与下一步

Phase 12 是“向图纸全自动转 3D 靠近”的第一步：单视图、2.5D、确定性。

后续阶段可以增加：

1. 多轮廓/多 Body 选择；
2. 拉伸方向、两侧对称、多个高度区间；
3. PDF/SVG 矢量路径导入；
4. OCR + LLM 视觉辅助的尺寸提取；
5. 多视图投影重建（高难度，需人工确认）。
