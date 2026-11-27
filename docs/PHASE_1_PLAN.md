# Phase 1 — 桥接与只读能力（实施计划）

## 1. 范围

只做链路与只读能力，不做建模/装配/出图。

- FreeCAD bridge（headless 优先）：
  - `bridge.ping`
  - `bridge.status`
  - `documents.list`
  - `documents.inspect`
- MCP server（stdio）：
  - `bridge_ping`
  - `bridge_status`
  - `document_list`
  - `document_inspect`
- MCP Resources：
  - `docs://architecture-prompt`
  - `docs://bridge-contract`
  - `schema://feature`
  - `schema://assembly`
  - `schema://drawing`
- 可复现骨架：`pyproject.toml`、README、测试、Phase 1 报告。

## 2. 目标目录结构

```text
src/freecad_ai_mcp/
  __init__.py
  __main__.py
  server.py
  config.py
  bridge/
    __init__.py
    protocol.py
    client.py
  tools/
    __init__.py
    bridge_tools.py
    document_tools.py
  resources.py
bridge/
  FreeCADMCPBridge/          # GUI addon（Mod/ 安装）
    Init.py
    InitGui.py
    workbench.py
    commands.py
    bridge_server.py
    dispatcher.py
    operations.py
    protocol.py
    state.py
  headless_bridge.py         # freecadcmd 入口
docs/
  ARCHITECTURE_PROMPT.md
  bridge-contract.md
  PHASE_0_GAP_ANALYSIS.md
  PHASE_1_PLAN.md
  PHASE_1_REPORT.md
  schemas/
    feature_spec.md
    assembly_spec.md
    drawing_spec.md
scripts/
  install_bridge.ps1
  run_headless_bridge.ps1
  acceptance_phase1.py
tests/
  test_protocol.py
  test_config.py
  test_read_only_tools.py
examples/
  phase1_read_only.py
```

## 3. 桥接契约（Phase 1）

- 传输：TCP `127.0.0.1`，NDJSON JSON-RPC 2.0，UTF-8。
- 认证：连接后第一帧 `auth` + token。
- 状态文件：`%APPDATA%\FreeCAD\FreeCADMCPBridge\bridge.json`，包含 `protocol/backend/host/port/token/pid/freecad_version/gui/assembly_available/started_at`。
- 方法：
  - `bridge.ping` → `{ok, backend, freecad_version, gui, assembly_available, protocol}`
  - `bridge.status` → `{ok, backend, pid, documents, active_document, queue_depth}`
  - `documents.list` → `{ok, documents:[{name,label,file,active,objects_count}], active}`
  - `documents.inspect` → `{ok, document:{name,label,file,active}, objects:[...], tree:[...], warnings:[]}`
- 错误：标准 JSON-RPC 码 + `-32000..-32007` 领域码；错误消息给出可操作建议。

## 4. 线程模型

- headless：TCP accept 线程只做 IO；请求入 `queue.Queue`；FreeCADCmd 主线程消费并返回。
- GUI：TCP accept 线程入队；QTimer 在 GUI 主线程消费。
- MCP 侧不并发调用；客户端串行请求。

## 5. 只读工具契约

### `bridge_ping`
- 输入：无。
- 前置：bridge 可达、token 有效。
- 返回：FreeCAD 版本、backend、GUI 状态、Assembly 可用性、协议版本。
- 失败：连接失败/认证失败/超时。

### `bridge_status`
- 输入：无。
- 返回：backend、pid、文档数、活动文档、队列深度。
- 失败：连接失败。

### `document_list`
- 输入：无。
- 返回：文档数组（名称、标签、文件、是否活动、对象数）。
- 失败：无文档时返回空数组，不报错。

### `document_inspect`
- 输入：`document`（可选，默认活动文档）。
- 前置：文档存在。
- 返回：文档摘要、对象摘要（名称、标签、类型、可见性、形状有效性、拓扑计数）、对象树、warnings。
- 失败：无活动文档 → `NO_DOCUMENT`；指定文档不存在 → `NOT_FOUND`。
- 禁止：返回裸 Face/Edge 编号作为选择器；只返回计数与结构摘要。

## 6. 验收

1. 生成样例文档（Phase 1 测试夹具，不属于 MCP 工具）。
2. 以 `FREECAD_MCP_OPEN` / `FREECAD_MCP_STATE_DIR` 环境变量启动 headless bridge。
3. 以**真实 MCP stdio 客户端**运行 `scripts/acceptance_phase1.py`（initialize / tools/list / tools/call / resources/list / resources/read）。
4. 调用 `bridge_ping` → FreeCAD 1.0.0，backend=headless。
5. 调用 `document_list` → 包含样例文档。
6. 调用 `document_inspect` → 包含 `Box`/`Body` 等对象，shape_valid=true。
7. 单元测试：协议、配置、工具转发。
8. 输出 `docs/PHASE_1_REPORT.md`。

## 7. 风险与对策

- GUI 模式下 Qt 事件循环与会话生命周期：Phase 1 先以 headless 验收；GUI addon 提供同一协议，后续用手动/自动化补测。
- 状态文件冲突：新 bridge 使用独立目录 `FreeCADMCPBridge`，不复用原型的 `FreeCADAIMCP`。
- MCP Resources API 在 SDK 2.x 有变化：实现前先探测 `MCPServer.resource` 的实际签名。
- 运行中的 Cline 可能缓存旧工具列表：Phase 1 完成后需要重载 MCP 连接。
- Qwen 评审可能指出 Phase 1 范围/契约问题：在实现前先完成一轮评审并修订本计划。

## 8. Qwen4-Max 评审修订（已吸收）

评审文件：`docs/QWEN_REVIEW_PHASE1_PLAN.md`（`qwen4-max` / `xhigh`）。

本计划在实现前按评审做了以下修订，实际实现见 `docs/PHASE_1_REPORT.md`：

- 验收改为真实 MCP stdio 客户端，不再使用直连 bridge 作为验收；
- 所有 MCP 工具统一返回 `{ok, objects_created, objects_modified, warnings, next_actions, data}`；
- Resources 增加打包副本（`src/freecad_ai_mcp/resources_data/`），安装态可读；
- 增加规格短名 ↔ MCP 工具 ↔ bridge 方法映射，明确 `document_*` 与 Phase 2 `model_*` 的边界；
- 错误增加 `suggestion` / `retryable`，traceback 只写 bridge 日志；
- headless 生命周期修复：顶层 `main()`、`parse_known_args`、相对脚本路径、环境变量传参、主循环保活、退出清理；
- 负路径、信封、Resources、打包资源测试补齐。

明确延期到 Phase 2–5 的项：多实例/按 backend 状态文件、token 轮换/权限、跨平台启动器、server 侧显式单飞测试、TechDraw/Assembly 深度探测、GUI 自动化 E2E、受限 `script_execute`。
