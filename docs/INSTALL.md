# 安装

## 前置条件

- Windows 10/11
- FreeCAD 1.0+（本项目在 1.0.0 上验证）
- Python 3.10+（MCP Server 使用；FreeCAD 内置 Python 不需要装第三方包）
- Cline / Claude Desktop / 其他支持 stdio 的 MCP 客户端

## 1. 安装 FreeCAD 插件

在仓库根目录执行：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_addon.ps1
```

默认安装到 `%APPDATA%\FreeCAD\Mod\FreeCADAIMCP`。如果已安装，加 `-Force` 覆盖：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_addon.ps1 -Force
```

手动安装：把 `addon\FreeCADAIMCP` 整个目录复制到 `%APPDATA%\FreeCAD\Mod\FreeCADAIMCP`。

重启 FreeCAD 后：

1. 在工作台选择器中选择 **AI MCP**。
2. 点击工具栏 **Start AI MCP Bridge**。
3. 控制台显示 `FreeCAD AI MCP bridge listening on 127.0.0.1:<port>`。
4. 状态文件写入 `%APPDATA%\FreeCAD\FreeCADAIMCP\bridge.json`。

## 2. 安装 MCP Server

```powershell
cd D:\cline桌面端\FreeCAD-AI-MCP-Server
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

验证：

```powershell
.\.venv\Scripts\python.exe -c "import freecad_ai_mcp; print(freecad_ai_mcp.__version__)"
.\.venv\Scripts\python.exe -m freecad_ai_mcp
```

第二条命令会启动 stdio MCP Server 并等待客户端；`Ctrl+C` 退出。正常情况下先看到启动日志，随后等待 JSON-RPC 输入。

## 3. 配置 Cline

编辑 `C:\Users\<你>\.cline\data\settings\cline_mcp_settings.json`，加入：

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

如果你把仓库放在其他位置，只改 `command`。也可以在 Cline 的 MCP 设置界面添加同样的命令/参数。

保存后重启 MCP 连接。先调用：

```text
freecad_status
freecad_ping
```

预期 `freecad_ping` 返回 FreeCAD 版本与 `gui: true`（GUI 进程）。

## 4. 启动时自动启动桥接（可选）

在 FreeCAD 的 Python 控制台执行一次：

```python
import FreeCAD
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/FreeCADAIMCP").SetBool("AutoStart", True)
```

之后每次切换到 AI MCP 工作台时，会在约 1 秒后自动启动桥接；点击 **Start AI MCP Bridge** 仍然可用。取消：

```python
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/FreeCADAIMCP").SetBool("AutoStart", False)
```

## 5. 远程/自定义连接（可选）

MCP Server 默认从状态文件读取 host/port/token。也可以显式覆盖：

| 环境变量 | 说明 |
|---|---|
| `FREECAD_AI_MCP_HOST` | 默认 `127.0.0.1` |
| `FREECAD_AI_MCP_PORT` | 默认 `8765` |
| `FREECAD_AI_MCP_TOKEN` | 覆盖状态文件中的 token |
| `FREECAD_AI_MCP_STATE_FILE` | 指定 `bridge.json` 路径 |
| `FREECAD_AI_MCP_STATE_DIR` | 指定包含 `bridge.json` 的目录 |
| `FREECAD_AI_MCP_TIMEOUT` | 客户端超时秒数，默认 60 |

远程使用建议通过 SSH 隧道转发 `127.0.0.1:<port>`，不要把端口直接暴露到公网。

## 6. 故障排查

| 现象 | 原因 / 处理 |
|---|---|
| `freecad_status` 显示 `token_configured: false` | 桥接未启动，或状态文件不存在。在 FreeCAD 中点击 Start，或检查 `%APPDATA%\FreeCAD\FreeCADAIMCP\bridge.json` |
| `Could not connect to FreeCAD ...` | FreeCAD 已关闭、端口变化或状态文件过期。重新 Start 桥接；必要时删除状态文件 |
| `No module named mcp` | Cline 配置指向了系统 Python，而不是 `.venv\Scripts\python.exe` |
| `No module named FreeCADAIMCP` | 插件未安装或 FreeCAD 未重启；检查 `%APPDATA%\FreeCAD\Mod\FreeCADAIMCP\InitGui.py` |
| 工作台列表没有 AI MCP | 目录层级错误（应为 `Mod\FreeCADAIMCP\InitGui.py`），或 FreeCAD 需要重启 |
| `GUI_REQUIRED` | 调用了截图/视角/Visibility，但当前是 FreeCADCmd 或无活动视图 |
| `TIMEOUT` | 操作太长或 FreeCAD 弹出了模态对话框；拆分操作、关闭弹窗 |
| 端口被占用 | 插件会自动尝试 8766–8775，最后使用临时端口；以状态文件为准 |
| 保存/导出报 `File already exists` | 传 `overwrite=true` |

## 7. 卸载

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\uninstall_addon.ps1
```

然后删除仓库目录（含 `.venv`），并从 Cline 的 MCP 配置中移除 `freecad-ai`。

## 8. 开发安装

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e . --no-build-isolation
.\.venv\Scripts\python.exe -m pytest -q
```

FreeCADCmd 冒烟测试与无界面 E2E 见 README 的「开发与测试」。
