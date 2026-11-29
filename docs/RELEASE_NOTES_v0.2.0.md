# FreeCAD AI MCP v0.2.0

**首个公开发布版本。** 面向 FreeCAD 1.0 的声明式 MCP 操作层：自然语言 → Schema → 编译器 → FreeCAD API，不让 LLM 直接猜 Face/Edge。

![快速开始](https://raw.githubusercontent.com/niko1major666/FreeCAD-AI-MCP-Server/main/docs/assets/quickstart.gif)

### 真实 FreeCAD GUI 录屏

![真实 FreeCAD GUI：MCP 建板、视图切换、增量修改](https://raw.githubusercontent.com/niko1major666/FreeCAD-AI-MCP-Server/main/docs/assets/quickstart-gui.gif)

> 真实 FreeCAD 1.0 窗口截帧（非合成）：建板、俯视/前视、鼠标滚轮缩放、`model_modify`
> 改为厚度 20 mm / 孔径 Ø12；仅裁剪、字幕与 GIF 量化。生成命令见 README §4.7。

## 亮点

- **桥接**：headless（`freecadcmd`）与 GUI（`freecad.exe`）bridge，state file + token，写操作主线程队列。
- **建模**：prismatic（pad/pocket/fillet/chamfer）、revolved、lofted、多孔、boolean fuse/common/cut 与链式 boolean；`model_modify` 增量修改并复用 Body。
- **装配**：placement-first；native Assembly `GroundedJoint` + `Fixed`（fixed/plane_coincident offset=0），movement assertion 通过。
- **出图**：TechDraw A4/A3、三视图/等轴测、ISO 比例；auto 与 explicit 线性/孔径/半径/链式尺寸；多页；PDF/SVG（GUI）与 DXF（headless）。
- **自然语言入口**：5 个 MCP Prompts、`docs://error-codes`、`examples://readme`、`examples://specs`、9 个示例规格。
- **工程化**：232 tests、Phase 2/3/3.5/4/6/7/8/9/10 验收脚本、wheel/sdist、CI（Python 3.11/3.12/3.13）。

## 安装

```powershell
git clone https://github.com/niko1major666/FreeCAD-AI-MCP-Server.git
cd FreeCAD-AI-MCP-Server
.\scripts\setup.ps1 -InstallBridge
.\scripts\start.ps1          # headless：建模/装配/DXF
# 或
.\scripts\start_gui.ps1      # GUI：PDF/SVG 出图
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

## 发布资产

- `freecad_ai_mcp-0.2.0-py3-none-any.whl`
- `freecad_ai_mcp-0.2.0.tar.gz`

## 文档

- [README](https://github.com/niko1major666/FreeCAD-AI-MCP-Server#readme)
- [示例](https://github.com/niko1major666/FreeCAD-AI-MCP-Server/blob/main/examples/README.md)
- [错误修复](https://github.com/niko1major666/FreeCAD-AI-MCP-Server/blob/main/docs/ERRORS.md)
- [最终审计](https://github.com/niko1major666/FreeCAD-AI-MCP-Server/blob/main/docs/FINAL_AUDIT.md)

## 验证

- `pytest`：232 passed
- `scripts/acceptance_all.ps1`：`ALL_ACCEPTANCE_OK`
- `scripts/build_release.ps1 -Verify`：`RELEASE_VERIFY_OK 0.2.0`
- CI：build + Python 3.11/3.12/3.13 全绿

## 已知限制

- 主要验证环境为 Windows + FreeCAD 1.0；其他平台需调整模板/路径。
- PDF/SVG 需要 GUI backend；headless 仅 DXF。
- 尺寸标注为 best-effort `partial`，不声称完整出图。
- native 装配仅 fixed/plane_coincident、offset=0；axial/distance 原生未实现。
- boolean 结果为 `Part::*`，不支持 `model_modify`。
