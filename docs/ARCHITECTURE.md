# 架构

## 1. 总览

项目由两个进程/两个部分组成：

| 组件 | 运行位置 | 职责 |
|---|---|---|
| `addon/FreeCADAIMCP` | FreeCAD GUI 进程内（Python 3.11） | Workbench、命令、本地 TCP 桥接、操作层实现 |
| `src/freecad_ai_mcp` | 独立 Python 3.10+ venv | MCP Server（stdio）、桥接客户端、45 个 MCP 工具 |

数据流：

```text
MCP Client (Cline)
  └─ stdio JSON-RPC ─► freecad-ai-mcp
                         └─ TCP NDJSON JSON-RPC ─► BridgeServer (FreeCAD GUI)
                                                      └─ QTimer 主线程队列
                                                           └─ OperationContext / Handlers
                                                                └─ FreeCAD Document
```

## 2. 组件职责

### 2.1 FreeCAD 插件

- `InitGui.py`：注册 `AIMCPWorkbench`。
- `workbench.py`：工作台激活时按 `AutoStart` 偏好调度桥接启动。
- `workbench.py` / `commands.py`：AI MCP 工具栏与命令（Start / Stop / Status）。
- `bridge_server.py`：绑定 `127.0.0.1`，生成 token，写入状态文件，接受客户端。
- `client_session.py`：单连接认证与 JSON-RPC 循环。
- `dispatcher.py`：把请求从 socket 线程搬到 GUI 主线程执行（QTimer）。
- `transactions.py`：自动事务、显式事务、预览回滚。
- `operations/*`：语义操作实现（文档、图元、草图、PartDesign、布尔、变换、导入导出、对象、事务、视图）。
- `state.py`：`%APPDATA%\FreeCAD\FreeCADAIMCP\bridge.json` 的原子读写。

### 2.2 MCP Server

- `server.py`：创建 `MCPServer`，注册所有工具，stdio 运行。
- `bridge.py`：TCP 客户端，认证、请求 id、超时、断线重连。
- `config.py`：从环境变量或状态文件发现 host/port/token。
- `tools/*`：45 个 `@mcp.tool()` 包装，参数校验由 MCP SDK/Pydantic 完成。

## 3. 连接生命周期

1. 用户在 FreeCAD 中点击 **Start AI MCP Bridge**。
2. `BridgeServer` 绑定端口（默认 8765，占用则尝试 8766–8775，最后用临时端口）。
3. 生成随机 token，写入状态文件（含 protocol、host、port、token、pid、FreeCAD 版本）。
4. MCP Server 启动时读取状态文件；首次调用时建立 TCP 连接。
5. 客户端第一帧必须是 `auth`，token 用 `hmac.compare_digest` 比较。
6. 认证成功后，MCP Server 复用该连接逐条发送请求。
7. FreeCAD 停止桥接或进程退出时删除状态文件；MCP Server 调用失败会自动重连一次并重新读取状态文件。

状态文件示例：

```json
{
  "protocol": 1,
  "host": "127.0.0.1",
  "port": 8765,
  "token": "…",
  "pid": 12345,
  "app": "FreeCAD",
  "version": "1.0.0",
  "addon_version": "0.1.0",
  "started_at": "2026-11-27T00:00:00+00:00"
}
```

## 4. 线程模型

- **socket 线程**：`BridgeServer` 的 accept 循环 + 每个连接一个线程；只做 IO 和排队，不碰 FreeCAD 文档 API。
- **GUI 主线程**：`Dispatcher` 的 QTimer 每 10ms 取最多 8 个请求执行；FreeCAD 的文档、视图、事务都在这里。
- **等待**：socket 线程用 `threading.Event` 等待主线程结果，默认 65 秒；MCP 客户端超时 60 秒，保证客户端先超时。
- **并发**：请求串行执行，避免 FreeCAD 非线程安全 API 的竞争。
- **长操作**：会阻塞 GUI（FreeCAD 本身如此），建议拆分成多个小操作。

## 5. 事务模型

FreeCAD 1.x 的 `openTransaction(name)` **不是嵌套事务**，而是设置“活动事务名”；第一次修改时自动创建事务。`abortTransaction()` / `commitTransaction()` 不接受事务 id。

因此操作层采用三种模式：

| 模式 | 触发条件 | 行为 | 返回 `_transaction.mode` |
|---|---|---|---|
| 自动 | 单个修改工具，且没有显式事务 | `openTransaction` → 执行 → `commitTransaction`；异常则 `abortTransaction` | `auto` |
| 显式 | 先调用 `transaction.begin` | 只 `openTransaction` 一次；后续修改直接加入；`commit` / `rollback` 结束 | `explicit` |
| 预览 | 修改工具带 `dry_run=true` | `openTransaction` → 执行 → 捕获结果 → `abortTransaction` | `preview` |

规则：

- 显式事务期间调用 `dry_run` 返回 `-32008`，避免把用户已经做的工作一起回滚。
- 显式事务绑定到一个文档；切换文档会返回 `-32002`。
- `TransactionManager._ensure_undo` 会把 `doc.UndoMode` 设为 `1`（FreeCADCmd 默认为 0，否则事务不生效）。
- 预览返回的对象名可能指向已被回滚的对象，只用于“预览结果”，不要据此再次操作。
- 每次自动/显式提交都会在 FreeCAD 的 Undo 栈里留下一个步骤。

## 6. 错误码

| 码 | 名称 | 典型场景 |
|---|---|---|
| -32600 | INVALID_REQUEST | JSON-RPC 结构错误 |
| -32601 | METHOD_NOT_FOUND | 未知方法 |
| -32602 | INVALID_PARAMS | 参数缺失/类型错误 |
| -32603 | INTERNAL_ERROR | 未捕获异常 |
| -32000 | OPERATION_FAILED | FreeCAD 操作失败（如建形失败） |
| -32001 | NOT_FOUND | 对象/文档/文件不存在 |
| -32002 | CONFLICT | 文件已存在、事务冲突、需要 confirm/force |
| -32003 | UNSUPPORTED | 不支持的类型/操作 |
| -32004 | TIMEOUT | 主线程未在超时内处理 |
| -32005 | AUTH_FAILED | token 不匹配 |
| -32006 | GUI_REQUIRED | 需要 GUI（截图、选择、Visibility） |
| -32007 | NO_DOCUMENT | 没有活动文档 |
| -32008 | PREVIEW_IN_TRANSACTION | 显式事务内使用 dry_run |
| -32009 | TRANSACTION_ACTIVE | 已有显式事务 |
| -32010 | NO_TRANSACTION | 没有显式事务可提交/回滚 |

## 7. 安全边界

- 只绑定回环地址；token 随机生成，权限依赖 Windows 用户目录 ACL。
- 不暴露任意 Python/宏执行。
- 路径必须绝对；导出/保存默认拒绝覆盖；`.FCStd` 只通过 `document.save` 写入。
- 拓扑链接属性（`Shape/Base/Tool/Profile/Support/AttachmentSupport`）不允许通过 `object.set_property` 修改。
- 删除有依赖的对象需要 `force=true`；删除/关闭需要 `confirm=true`。
- 视图相关工具在 FreeCADCmd 下返回 `-32006`，不会静默失败。

## 8. 扩展新操作

以“创建一个圆环”为例：

1. 在 `addon/FreeCADAIMCP/operations/` 新建模块：
   ```python
   from .helpers import mutating
   from .registry import method

   @method("demo.donut")
   @mutating()
   def donut(ctx, params):
       doc = ctx.active_document(params.get("document"))
       ...
       return {"ok": True}
   ```
2. 在 `operations/__init__.py` 的 import 列表加入模块名。
3. 在 `src/freecad_ai_mcp/tools/` 新建模块：
   ```python
   from .common import call

   def register(mcp, bridge):
       @mcp.tool()
       def freecad_demo_donut(radius: float = 10.0) -> dict:
           """Create a demo donut."""
           return call(bridge, "demo.donut", radius=radius)
   ```
4. 在 `tools/__init__.py` 的 `MODULES` 列表加入模块。
5. 补 pytest（工具转发）与 `tests/freecad_smoke.py`（FreeCADCmd）验证。

## 9. 设计取舍

- **独立 MCP Server 而不是把 MCP 塞进 FreeCAD**：FreeCAD 内置 Python 不装第三方依赖，升级风险低；MCP Server 可以用自己的 venv。
- **Socket 而不是纯 stdio**：GUI 进程的 stdio 不可靠，且需要保留“操作已打开的会话”的能力。
- **不用任意 Python 执行**：换来可预览、可撤销、可审计和高层语义；代价是工具面需要持续扩展。
- **单活动事务**：FreeCAD 1.x 本身不支持嵌套，强行模拟会引入不可预期的回滚行为。
- **QTimer 队列**：比直接在线程里调用 FreeCAD API 安全；代价是长操作会阻塞 GUI。
