# FreeCAD AI 操作层 MCP Server

**FreeCAD AI Operation Layer MCP Server** — 通过 Model Context Protocol 让 AI 安全地操作正在运行的 FreeCAD 会话。

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![FreeCAD](https://img.shields.io/badge/FreeCAD-1.0%2B-orange)
![MCP](https://img.shields.io/badge/MCP-2.3%2B-purple)
![License](https://img.shields.io/badge/license-MIT-green)

## 这是什么

大多数 FreeCAD MCP 项目把 FreeCAD API 暴露成工具，并允许 AI 执行任意 Python。本项目关注的是**操作层**：

- **事务化**：每个修改自动提交为一个可撤销的 FreeCAD 事务，或加入显式事务。
- **可预览**：所有修改工具都支持 `dry_run=true`，在回滚事务中执行并返回预期结果。
- **语义化**：文档、草图、约束、Pad/Pocket/Fillet/Chamfer、布尔、变换、导入导出等高层操作，而不是 `exec()`。
- **可审计**：本地回环 + token 认证 + 路径校验 + 危险操作确认。

## 架构

```
┌──────────────┐   stdio    ┌──────────────────┐   TCP + JSON-RPC   ┌──────────────────────────┐
│ MCP Client   │◄──────────►│ freecad-ai-mcp   │◄──────────────────►│ FreeCAD Addon (Workbench)│
│ (Cline etc.) │            │ (Python, venv)   │  127.0.0.1:8765    │ QTimer main-thread queue │
└──────────────┘            └──────────────────┘                    └────────────┬─────────────┘
                                                                                 │
                                                                       ┌─────────▼─────────┐
                                                                       │ FreeCAD Document  │
                                                                       │ Undo / Transactions│
                                                                       └───────────────────┘
```

- `addon/FreeCADAIMCP`：安装在 FreeCAD 里的 Workbench，启动本地桥接服务。
- `src/freecad_ai_mcp`：独立 Python MCP Server，用 stdio 与 AI 客户端通信。
- 桥接协议：NDJSON JSON-RPC 2.0，token 认证，状态文件 `%APPDATA%\FreeCAD\FreeCADAIMCP\bridge.json`。

## 功能

- **45 个 MCP 工具**，覆盖：
  - 场景/对象检查、选择、属性
  - 文档创建/打开/保存/关闭/切换
  - Part 图元：Box/Cylinder/Sphere/Cone/Torus/Wedge
  - Sketcher：创建草图、直线/圆/圆弧/矩形/多段线、常用约束、求解校验
  - PartDesign：Body、Pad、Pocket、Fillet、Chamfer
  - Part 布尔：Cut/Fuse/Common/MultiFuse
  - 变换：移动/旋转/设置 Placement
  - 导入导出：STEP/IGES/BREP/STL/OBJ/FCStd
  - 事务：begin/commit/rollback、undo/redo、history
  - 视图：fit/预设视角/PNG 截图
- 所有修改工具支持 `dry_run` 预览。
- 危险操作（删除对象、关闭文档）必须 `confirm=true`。
- 路径必须为绝对路径；导出默认不覆盖已有文件。

## 环境要求

| 组件 | 版本 |
|---|---|
| FreeCAD | 1.0+（Windows 已验证；Linux/macOS 理论可用） |
| Python（MCP Server） | 3.10+ |
| MCP SDK | `mcp>=2.3.0` |
| MCP 客户端 | Cline / Claude Desktop / 其他支持 stdio 的客户端 |

## 快速开始（Windows）

### 1. 安装 FreeCAD 插件

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_addon.ps1
```

重启 FreeCAD → 选择 **AI MCP** 工作台 → 点击 **Start AI MCP Bridge**。
控制台会显示监听地址，并在 `%APPDATA%\FreeCAD\FreeCADAIMCP\bridge.json` 写入端口与 token。

可选：切换到 AI MCP 工作台时自动启动桥接。在 FreeCAD 的 Python 控制台执行一次：

```python
import FreeCAD
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/FreeCADAIMCP").SetBool("AutoStart", True)
```

### 2. 安装 MCP Server

```powershell
cd D:\cline桌面端\FreeCAD-AI-MCP-Server
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

### 3. 在 Cline 中配置

编辑 `C:\Users\<你>\.cline\data\settings\cline_mcp_settings.json`（或在 Cline 的 MCP 设置里添加）：

```json
{
  "mcpServers": {
    "freecad-ai": {
      "type": "stdio",
      "command": "D:\\cline桌面端\\FreeCAD-AI-MCP-Server\\.venv\\Scripts\\python.exe",
      "args": ["-m", "freecad_ai_mcp"],
      "disabled": false,
      "autoApprove": []
    }
  }
}
```

重启 MCP 连接后，先调用 `freecad_status` / `freecad_ping`。

## 推荐工作流

```text
freecad_status
freecad_ping
freecad_scene_summary
freecad_transaction_begin {"label": "build bracket"}
freecad_body_create
freecad_sketch_create {"body": "Body", "plane": "XY"}
freecad_sketch_add_geometry {"sketch": "Sketch", "geometry": [{"type": "rectangle", "corner1": [0,0], "corner2": [80,40]}]}
freecad_sketch_add_constraint {"sketch": "Sketch", "constraints": [{"type": "distance_x", "geometry1": 0, "point1": 1, "geometry2": 0, "point2": 2, "value": 80}]}
freecad_partdesign_pad {"sketch": "Sketch", "length": 8}
freecad_partdesign_fillet {"base": "Pad", "edges": [1,2], "radius": 2}
freecad_transaction_commit
freecad_export {"path": "D:\\models\\bracket.step", "overwrite": true}
```

预览某个操作：

```text
freecad_primitive_create {"kind": "box", "length": 20, "dry_run": true}
```

`dry_run` 会在一个回滚事务中执行，返回“本应创建/修改什么”，不会改变文档。

## 工具一览

| 分组 | 工具 |
|---|---|
| 连接 | `freecad_status`, `freecad_ping`, `freecad_reconnect`, `freecad_capabilities` |
| 场景 | `freecad_scene_summary`, `freecad_object_info`, `freecad_selection`, `freecad_object_properties` |
| 文档 | `freecad_document_list` / `create` / `open` / `save` / `close` / `activate` |
| 图元 | `freecad_primitive_create` |
| 草图 | `freecad_sketch_create` / `add_geometry` / `add_constraint` / `validate` / `summary` |
| PartDesign | `freecad_body_create`, `freecad_partdesign_pad` / `pocket` / `fillet` / `chamfer` |
| 布尔 | `freecad_boolean` |
| 变换 | `freecad_transform_move` / `rotate` / `set_placement` / `info` |
| 导入导出 | `freecad_export`, `freecad_import` |
| 对象 | `freecad_object_set_property`, `freecad_object_delete` |
| 事务 | `freecad_transaction_begin` / `commit` / `rollback` / `status`, `freecad_undo` / `redo`, `freecad_history_info` |
| 视图 | `freecad_view_fit` / `isometric` / `set` / `screenshot` |

完整参数见 [docs/TOOLS.md](docs/TOOLS.md)。

## 事务与预览

FreeCAD 1.x 的事务**不可嵌套**。本项目采用：

- **自动事务**：单个修改工具默认 `openTransaction` → 执行 → `commitTransaction`，一次操作 = 一步撤销。
- **显式事务**：`freecad_transaction_begin` 后，所有修改加入同一事务，`commit` / `rollback` 一次完成。显式事务期间禁止 `dry_run`（否则会回滚掉用户的工作）。
- **预览**：`dry_run=true` 时在一个临时事务中执行，捕获结果后 `abortTransaction`，返回 `_transaction.mode = "preview"`。

返回结果中的 `_transaction` 字段会标明本次操作的模式：

```json
{"mode": "auto | explicit | preview", "label": "create", "committed": true}
```

详见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

## 安全模型

- 桥接只绑定 `127.0.0.1`，随机端口 + 随机 token，token 写入当前用户的 `%APPDATA%`。
- 不提供任意 Python 执行工具。
- 文件路径必须是绝对路径；导出默认不覆盖；`.FCStd` 保存/关闭有明确语义。
- 删除对象/关闭文档需要 `confirm=true`；有依赖的对象需要 `force=true`。
- `object.set_property` 只允许安全类型（长度/角度/布尔/字符串等），拒绝 `Shape/Base/Tool/Profile/Support` 等拓扑链接。
- 建议不要把桥接端口暴露到公网；如需远程，使用 SSH 隧道或受控反向代理，并设置 `FREECAD_AI_MCP_HOST/PORT/TOKEN`。

## 开发与测试

```powershell
# 单元测试（不需要 FreeCAD）
.\.venv\Scripts\python.exe -m pytest -q

# FreeCADCmd 操作层冒烟测试
& 'D:\freecad\bin\freecadcmd.exe' 'tests\freecad_smoke.py'

# 无界面桥接 + MCP 全链路 E2E
& 'D:\freecad\bin\freecadcmd.exe' 'scripts\headless_bridge.py'   # 终端 A
.\.venv\Scripts\python.exe 'scripts\e2e_headless_client.py'       # 终端 B
```

已验证环境：FreeCAD 1.0.0 / 内置 Python 3.11.10 / Windows / MCP SDK 2.3.0。
`tests/freecad_smoke.py` 覆盖文档、图元、草图+约束、Pad、Fillet、布尔、STEP/STL 导出、预览回滚、显式事务回滚、删除、属性修改与保存。

## 目录结构

```
addon/FreeCADAIMCP/      FreeCAD Workbench + 本地桥接 + 操作层
src/freecad_ai_mcp/      独立 MCP Server（stdio）+ 桥接客户端 + 45 个工具
tests/                   pytest 单元测试 + FreeCADCmd 冒烟测试
scripts/                 安装、无界面桥接、E2E、API 探针
docs/                    架构、安装、工具、协议
```

## 路线图

- [ ] GUI 端到端自动化测试（当前已验证 FreeCADCmd 全链路）
- [ ] 更多 PartDesign 特征（Revolution/Loft/Sweep/Thickness）
- [ ] 草图约束的批量校验与冲突诊断
- [ ] 装配（Assembly）操作层
- [ ] 操作历史导出/回放（审计）
- [ ] macOS/Linux 验证

## License

MIT © 2026 niko1major666
