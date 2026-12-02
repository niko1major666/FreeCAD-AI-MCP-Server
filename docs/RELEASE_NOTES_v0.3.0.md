# FreeCAD AI MCP v0.3.0

**DXF 图纸导入（单视图 2.5D）**。在 v0.2.0 的桥接、建模、装配、出图之上，新增
`drawing_analyze` / `drawing_import`，把闭合 DXF 轮廓转换为可继续 `model_modify` 的
PartDesign Body。

![快速开始](https://raw.githubusercontent.com/niko1major666/FreeCAD-AI-MCP-Server/main/docs/assets/quickstart.gif)

### 真实 FreeCAD GUI 录屏

![真实 FreeCAD GUI：MCP 建板、视图切换、增量修改](https://raw.githubusercontent.com/niko1major666/FreeCAD-AI-MCP-Server/main/docs/assets/quickstart-gui.gif)

> 真实 FreeCAD 1.0 窗口截帧（非合成）：建板、俯视/前视、鼠标滚轮缩放、`model_modify`
> 改为厚度 20 mm / 孔径 Ø12；仅裁剪、字幕与 GIF 量化。

## 亮点

- **DXF 图纸导入**：`LINE` / `ARC` / `CIRCLE` / `LWPOLYLINE` / 2D `POLYLINE`，展开
  `INSERT` 块；支持精确圆弧、bulge、单位/比例/图层/闭合容差。
- **单视图 2.5D**：一个外闭合轮廓 + 多个孔 → `pad` + `through_all pocket`；多个独立外轮廓
  需按图层拆分（返回结构化错误，不静默选择）。
- **可参数化**：导入结果是 PartDesign Body，可继续 `model_modify`、装配、TechDraw 出图。
- **先分析再写入**：`drawing_analyze` 返回 bbox/外轮廓/孔/图层/警告/SVG 预览；
  `drawing_import(dry_run=true)` 返回 FeatureSpec/payload，不创建对象。
- **既有能力**：headless/GUI bridge、prismatic/revolved/lofted/boolean、placement + native
  assembly、TechDraw PDF/SVG/DXF、Prompts/Resources。
- **工程化**：246 tests、Phase 12 真实 MCP + FreeCAD 验收、wheel/sdist、CI 三版本矩阵。

## 安装

```powershell
git clone https://github.com/niko1major666/FreeCAD-AI-MCP-Server.git
cd FreeCAD-AI-MCP-Server
.\scripts\setup.ps1 -InstallBridge
.\scripts\start.ps1          # headless：建模/装配/DXF
# 或
.\scripts\start_gui.ps1      # GUI：PDF/SVG 出图
```

DXF 可选依赖：

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dxf]"
```

MCP 客户端配置：

```json
{
  "mcpServers": {
    "freecad-ai": {
      "type": "stdio",
      "command": "<repo>\\.venv\\Scripts\\python.exe",
      "args": ["-m", "freecad_ai_mcp"]
    }
  }
}
```

## 使用示例

```text
drawing_analyze(path="D:\\...\\examples\\dxf\\plate_with_holes.dxf")

drawing_import(path="D:\\...\\examples\\dxf\\plate_with_holes.dxf", height=10, dry_run=true)

drawing_import(path="D:\\...\\examples\\dxf\\plate_with_holes.dxf", height=10)
```

## 发布资产

- `freecad_ai_mcp-0.3.0-py3-none-any.whl`
- `freecad_ai_mcp-0.3.0.tar.gz`
- `plate_with_holes.dxf`（示例图纸）

## 文档

- [README](https://github.com/niko1major666/FreeCAD-AI-MCP-Server#readme)
- [DXF 导入契约](https://github.com/niko1major666/FreeCAD-AI-MCP-Server/blob/main/docs/drawing_import.md)
- [Phase 12 报告](https://github.com/niko1major666/FreeCAD-AI-MCP-Server/blob/main/docs/PHASE_12_REPORT.md)
- [示例](https://github.com/niko1major666/FreeCAD-AI-MCP-Server/blob/main/examples/README.md)

## 验证

- `pytest`：246 passed
- `scripts/acceptance_all.ps1 -Only phase12`：`PHASE_12_ACCEPTANCE_OK`
- 100×60×10 板 + 2×Ø10 孔：volume 58429.203673 mm³
- 圆弧槽孔：volume 57214.601837 mm³
- `model_modify(height=20)`：volume 116858.407346 mm³
- `scripts/build_release.ps1 -Verify`：`RELEASE_VERIFY_OK 0.3.0`
- CI：build + Python 3.11/3.12/3.13 全绿

## 已知限制

- 仅单视图；不支持多视图自动重建、PDF/图片扫描自动识别。
- 仅一个独立外轮廓；多外轮廓需按图层拆分。
- 不支持嵌套岛、spline/ellipse/hatch、3D DXF、多高度/拔模。
- 主要验证环境为 Windows + FreeCAD 1.0；其他平台需调整模板/路径。
