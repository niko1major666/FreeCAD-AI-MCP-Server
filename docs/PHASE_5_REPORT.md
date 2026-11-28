# Phase 5 Report — 打包、示例与可用性

## 1. 结论

Phase 5 完成：项目可通过 `scripts/setup.ps1` 一条命令创建 venv/安装/pytest；headless 与 GUI bridge
各有一条启动脚本；`examples/` 提供三条自然语言 → 工具调用示例与可校验 JSON；干净 venv 安装、
导入与 179 个测试均通过。

- 测试：`python -m pytest` → **179 passed**
- 干净环境：fresh venv + `pip install -e ".[dev]"` → `CLEAN_IMPORT_OK 0.1.0`、`SERVER_OK MCPServer`、
  `179 passed`
- Phase 4 验收：`PHASE_4_ACCEPTANCE_OK`（headless + offscreen GUI）
- Phase 3 回归：`PHASE_3_ACCEPTANCE_OK`

## 2. 一键脚本

| 脚本 | 用途 |
|---|---|
| `scripts/setup.ps1` | 创建 `.venv`、`pip install -e ".[dev]"`、pytest；`-InstallBridge` 同时安装 GUI addon |
| `scripts/start.ps1` | 启动 headless bridge（`freecadcmd`），支持 `-Open`/`-Port` |
| `scripts/start_gui.ps1` | 启动仓库内 GUI bridge（`freecad.exe`），启用 PDF/SVG |
| `scripts/gui_bridge.py` | GUI bridge 入口：`server_manager.start_server()`，由 FreeCAD GUI 事件循环保活 |
| `scripts/install_bridge.ps1` | 把 `FreeCADMCPBridge` addon 复制到 `%APPDATA%\FreeCAD\Mod` |

`setup.ps1 -SkipTests` 已实测退出 0；`gui_bridge.py` 经 `freecad.exe` 启动后状态文件为
`backend=gui, gui=True`。

## 3. 自然语言示例

`examples/README.md` 提供三条完整链路：

1. **建模**：100×60×12 板 + 中心 Ø8.5 通孔 → `model_create`（`specs/plate.json`）。
2. **装配**：20×20×30 立板固定到板顶面 → `model_create` → `assembly_create` → `assembly_inspect`
   （`specs/riser.json`、`specs/assembly.json`）。
3. **出图**：A4 横向四视图、自动 ISO 比例、partial 尺寸、PDF → `drawing_create` →
   `drawing_export` → `drawing_inspect`（`specs/drawing.json`）。

`tests/test_examples.py` 会加载这些 JSON 并运行 FeatureSpec/AssemblySpec/DrawingSpec 编译器，
防止示例漂移。

## 4. 干净环境验收

```powershell
# 新 venv
python -m venv <temp>\clean
<temp>\clean\Scripts\python.exe -m pip install -e "D:\cline桌面端\FreeCAD-AI-MCP-Server[dev]"
<temp>\clean\Scripts\python.exe -c "from freecad_ai_mcp.server import create_server; print(type(create_server()).__name__)"
<temp>\clean\Scripts\python.exe -m pytest -q D:\cline桌面端\FreeCAD-AI-MCP-Server\tests
```

实测结果：安装成功；`MCPServer` 可创建；179 passed。MCP 客户端配置仍使用项目 `.venv` 的
`python -m freecad_ai_mcp`（README §4.3）。

## 5. 当前可用能力与限制

可用：

- 声明式 prismatic 建模（pad/pocket/fillet/chamfer），`model_create/inspect/list`。
- placement-first 装配（fixed/plane_coincident 刚性；axial/distance 记录并告警），
  `assembly_create/add_joint/solve/inspect/list`。
- TechDraw 页面/视图/ISO 比例/部分尺寸；GUI 下 PDF/SVG，headless 下 DXF。
- MCP Resources：`schema://feature`、`schema://assembly`、`schema://drawing`、`docs://bridge-contract`。

限制：

- `model_modify` 未实现；增量修改需重新 `model_create`。
- 原生 Assembly joint（3.5）未启用，placement 后端不提供真实自由度约束。
- 出图尺寸是 best-effort；无孔径/圆角/链式/公差；headless 无法投影视图。
- Windows/FreeCAD 1.0 路径与模板名按本机安装选择；A3 portrait 使用 CN 模板 fallback。
- GUI bridge 需要 `freecad.exe` 事件循环；headless 的 PDF/SVG 明确返回 `GUI_REQUIRED`。

## 6. 下一步（可选）

1. Phase 3.5：原生 Assembly joint spike（movement assertion 后决定是否替换 placement）。
2. `model_modify`：基于 FeatureSpec patch 的增量更新，提升自然语言迭代体验。
3. 尺寸增强：孔径/半径、显式尺寸列表、多图纸/多页。
4. 发布：wheel/sdist、安装说明、示例截图与 CI 矩阵。
