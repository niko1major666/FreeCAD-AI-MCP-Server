# 错误码与修复指南

MCP 工具失败时返回 `isError`，`data` 含 `code`、`message`、`suggestion`/`hint`、`retryable`。
本页按域列出最常见错误与可操作修复。

## 1. 桥接 / 连接

| code | 含义 | 修复 |
|---|---|---|
| `CONNECTION_FAILED` | 没有可连接的 bridge | 运行 `.\scripts\start.ps1`（headless）或 `.\scripts\start_gui.ps1`，再 `bridge_ping` |
| `AUTH_FAILED` | state file token 过期 | 重启 bridge；MCP 会重新读取 state file |
| `TIMEOUT` | FreeCAD 忙/弹窗 | 关闭模态窗口，重试；GUI 下确保事件循环未被阻塞 |
| `NO_DOCUMENT` | 当前没有活动文档 | 先 `model_create` 或 `document_list` 后指定 `document` |
| `NOT_FOUND` | 文档/对象/页面不存在 | 先 `document_list` / `document_inspect` / `model_list`，使用返回的 Name |

## 2. FeatureSpec / 建模

| code | 含义 | 修复 |
|---|---|---|
| `SCHEMA_INVALID` | JSON Schema 校验失败 | 读取 `schema://feature`，检查字段名/类型/必填项 |
| `UNSUPPORTED_TYPE` | 未实现的 `type` | 当前支持 `prismatic` / `revolved` / `boolean`；lofted 未实现 |
| `SELECTOR_NOT_FOUND` | 操作引用了未声明 sketch | 把 sketch 加入 `sketches[]`，使用 `sketch:<name>` |
| `SELECTOR_SYNTAX` | 选择器格式错误 | 使用语义选择器；不要裸 `Face6`/`Edge12` |
| `GEOMETRY_INFEASIBLE` | 几何不可行 | 看 `data.details`：孔越界、pocket 过深、fillet 过大等 |
| `OPERATION_FAILED` | FreeCAD 构建/导出失败 | 看 `suggestion`；确认 shape 有效、选择器命中 |
| `PATCH_INVALID` | patch 字段/类型错误 | `parameters` 必须是数字；`operations` 必须是非空数组 |
| `PATCH_NAME_IMMUTABLE` | 试图改 `spec.name` | Body 标识不可变；用 `patch.output` 改输出名 |
| `SPEC_NOT_FOUND` | Body 没有 `MCPFeatureSpec` | 用 `model_create` 重建该 Body 后再 `model_modify` |
| `REVOLVE_PROFILE_CROSSES_AXIS` | 旋转 profile 跨轴 | 将矩形/圆完全移到 `V_Axis`/`H_Axis` 一侧 |
| `LOFT_PLANES_MISMATCH` | loft sections 用了不同 plane | 所有 section 用同一 `plane`，用 `offset` 拉开距离 |
| `LOFT_DEGENERATE_SECTIONS` | section offsets 重复 | 给每层不同 `offset` |
| `LOFT_SECTIONS_INVALID` | section 重复/为空或 closed 不足 3 层 | 检查 profile/sections；closed 至少 3 个截面 |
| `BOOLEAN_FORWARD_REFERENCE` | boolean 引用了后续结果 | 按创建顺序排列 fuse/common/cut |
| `BOOLEAN_SOURCES_INVALID` | 布尔源为空/重复/自我/结果名重复 | `fuse/common` ≥2 个对象；`cut` 的 base 不能在 tools 中；结果名唯一 |
| `DRAWING_DIMENSION_REQUEST_INVALID` | explicit 缺少/非法 dimension_requests | 提供 `[{view,kind}]`，kind ∈ longest/length/width/diameter/radius/chain |
| `DRAWING_DIMENSION_VIEW_UNKNOWN` | 尺寸请求引用了不存在的视图 | 用 views[] 中的 type/label（front/top/right…） |
| `TYPE_OPERATION_MISMATCH` | 类型与操作不匹配 | prismatic 用 pad/pocket；revolved 用 revolve；boolean 用 fuse/common/cut |

## 3. AssemblySpec / 装配

| code | 含义 | 修复 |
|---|---|---|
| `ASSEMBLY_SCHEMA_INVALID` | AssemblySpec 不合法 | 读取 `schema://assembly` |
| `ASSEMBLY_PART_UNKNOWN` | `parts[].ref` 未声明 | 检查 ref/source |
| `ASSEMBLY_SELECTOR_UNKNOWN_PORT` | 语义端口不存在 | 用 `topmost_planar_face`/`bottommost_planar_face`/`hole_axis` 等；看 `available_selectors` |
| `ASSEMBLY_GEOMETRY_UNAVAILABLE` | 端口没有可用几何 | 确认零件有对应面/孔；placement 可先跑，native 需要 face |
| `ASSEMBLY_MATE_NOT_SOLVED` | axial/distance 仅记录 | 使用 placement 并接受 warning；native 不支持这些 mate |
| `ASSEMBLY_NATIVE_GROUND_REQUIRED` | native 没有 grounded part | 至少一个 `grounded:true` |
| `ASSEMBLY_NATIVE_UNSUPPORTED_MATE` | native 不支持 axial/distance/offset/reverse | 改 `fixed`/`plane_coincident` + offset=0 + reverse=false，或改 placement |
| `ASSEMBLY_NATIVE_GEOMETRY_REQUIRED` | native 端口没有 FaceN | 重新 `assembly_create`（让 geometry 回填）或改 placement |
| `PLACEMENT_MISMATCH:<ref>` | placement 零件在 bridge 外被移动 | 调用 `assembly_solve` 重放，或重新 `assembly_create` |

## 4. 图纸导入

| code | 含义 | 修复 |
|---|---|---|
| `DXF_OPEN_PROFILE` | DXF 轮廓未闭合 | 闭合轮廓或增大 tolerance |
| `DXF_NESTED_ISLANDS` | 孔中孔 | 拆分/简化图纸 |
| `SVG_NO_CLOSED_PROFILE` | SVG 无闭合轮廓 | 使用闭合 path 或 shape |
| `SVG_LAYER_NOT_FOUND` | SVG id 不存在 | 使用实际 path id |
| `PDF_NO_VECTOR_GEOMETRY` | 扫描/无矢量页 | 用矢量 PDF 或图片剪影 |
| `PDF_NO_MATCHING_GEOMETRY` | 颜色/线宽过滤后为空 | 放宽过滤 |
| `PDF_NO_CLIP_GEOMETRY` | 裁剪框内无完整图元 | 扩大 clip |
| `PDF_CLIP_INVALID` | clip 格式错误 | `[xmin,ymin,xmax,ymax]` mm |
| `IMAGE_PIXELS_PER_MM_INVALID` | 图片缺少比例 | 提供 pixels_per_mm |
| `IMAGE_MODE_INVALID` | mode 不是 silhouette/line | 使用 `mode="line"` 或 `"silhouette"` |
| `IMAGE_GAP_CLOSE_INVALID` | gap_close 超出 0..50 | 使用 2–6，逐步增大 |
| `IMAGE_NO_CONTOUR` | 无剪影轮廓 | 调 threshold/invert 或用矢量图 |
| `IMAGE_DEPENDENCY_MISSING` | 未安装 OpenCV | `pip install -e ".[image]"` |

## 5. DrawingSpec / 出图

| code | 含义 | 修复 |
|---|---|---|
| `DRAWING_SCHEMA_INVALID` | DrawingSpec 不合法 | 读取 `schema://drawing` |
| `DRAWING_SCALE_OVERFLOW` | 没有 ISO 比例能容纳视图 | 换更大图纸、减少视图或显式更小比例 |
| `DRAWING_OUTPUT_EXTENSION` | format 与 path 扩展名不一致 | 例：format=pdf → path 以 `.pdf` 结尾 |
| `GUI_REQUIRED` | PDF/SVG 需要 GUI 后端 | 运行 `.\scripts\start_gui.ps1`，或 headless 用 DXF |
| `VIEW_GEOMETRY_UNAVAILABLE` | headless 视图无投影边 | DXF 仅模板；需要 GUI 才能得到有效视图 |
| `DIMENSIONING_REQUIRES_GUI` | headless 尺寸不可用 | GUI 下 auto 尺寸；headless 接受 partial/无尺寸 |
| `DRAWING_HAS_NO_VIEWS` | 页面没有视图 | 检查 `drawing_create` 是否成功 |
| `CONFLICT` | 输出文件已存在 | `drawing_export(overwrite=true)` 或换路径 |

## 6. 通用原则

- 先读 Resource（`schema://feature`、`schema://assembly`、`schema://drawing`），再生成 JSON。
- 所有公共输入使用语义名称/端口；不要向用户索取裸 Face/Edge。
- `suggestion`/`hint` 是给 Agent 的下一步；失败后不要盲目重试同样的参数。
- 写操作前先 `document_list`/`model_list`/`assembly_inspect`，避免猜 Name。
- 需要详细 wire 协议时读 `docs://bridge-contract`。
