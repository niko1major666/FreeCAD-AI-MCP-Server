# FreeCAD AI MCP Server v0.4.0

日期：2026-12-02

## 亮点

v0.4.0 把“图纸 → 参数化 3D”从单视图 DXF 扩展到多种输入：

- **DXF 多外轮廓 / 多 Body**：`profiles="all"` 为每个独立外轮廓创建 Body。
- **逐轮廓高度**：`heights=[10, 5]` 为每个 profile 指定拉伸厚度。
- **SVG 矢量导入**：96 dpi 视口 → mm；路径/矩形/圆/多边形；开放路径忽略。
- **PDF 矢量导入**：单页 drawings → mm；支持 page、scale、min_area。
- **PDF 噪声过滤**：`color`、`min_width`、`max_width`、`clip`。
- **SVG id 过滤**：`layer` 按 path id 选取轮廓。
- **位图剪影**：PNG/JPG/TIFF/WEBP + `pixels_per_mm`。
- **位图线稿模式**：`mode="line"`，白底黑线外轮廓/孔。
- **断线修复**：`gap_close` 像素闭运算，恢复不连续扫描外框。
- 所有输入都走同一条 `Profile → FeatureSpec → PartDesign Body` 管线，输出仍是可参数化 Body，
  不是不可编辑的 mesh/死实体。

## 安装

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dxf,vector,image]"
```

- 核心：`mcp==2.3.0`, `jsonschema`
- DXF：`ezdxf`
- SVG/PDF：`svgelements`, `pymupdf`
- 位图：`opencv-python-headless`, `pillow`

## 快速示例

```text
drawing_analyze(path="part.dxf")
drawing_import(path="part.dxf", profiles="all", heights=[10, 5])

drawing_analyze(path="part.svg")
drawing_import(path="part.svg", height=10)

drawing_analyze(path="part.pdf", page=1, color="000000", clip=[0,0,100,60])
drawing_import(path="part.pdf", page=1, height=10)

drawing_analyze(path="scan.png", pixels_per_mm=10, mode="line", gap_close=6)
drawing_import(path="scan.png", pixels_per_mm=10, mode="line", gap_close=6, height=10)
```

## 验收

- 全量测试：263 passed
- Phase 15/16/19/20/21 acceptance scripts:
  - `PHASE_15_ACCEPTANCE_OK`
  - `PHASE_16_ACCEPTANCE_OK`
  - `PHASE_19_ACCEPTANCE_OK`
  - `PHASE_20_ACCEPTANCE_OK`
  - `PHASE_21_ACCEPTANCE_OK`
- `build_release.ps1 -Verify` → `RELEASE_VERIFY_OK 0.4.0`

## 已知限制

- 单视图 2.5D；不做多视图自动重建。
- 无孔中孔/嵌套岛、spline/ellipse/hatch 解析。
- 位图线稿不含 OCR/尺寸识别，`pixels_per_mm` 需手工提供。
- `gap_close` 是形态学修复，可能改变轮廓或填掉小孔。
- 多 Body 创建非事务性：中途失败可能留下部分对象。
- 仅 Windows + FreeCAD 1.0 为主要验证环境。

## 资产

- `freecad_ai_mcp-0.4.0-py3-none-any.whl`
- `freecad_ai_mcp-0.4.0.tar.gz`
- `examples/dxf/plate_with_holes.dxf`
- `examples/svg/plate_with_hole.svg`

详见 `docs/PHASE_15_REPORT.md` … `docs/PHASE_21_REPORT.md`。
