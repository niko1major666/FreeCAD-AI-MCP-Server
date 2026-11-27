# Qwen4-Max 独立评审 — Phase 1 计划

- 模型：`qwen4-max`
- 推理强度：`xhigh`
- 用时：266.3s
- usage：`{"prompt_tokens": 5901, "total_tokens": 29828, "completion_tokens": 23927, "prompt_tokens_details": {"cached_tokens": 5888, "text_tokens": 5901}, "completion_tokens_details": {"reasoning_tokens": 20574}}`

## 评审结论

总体判断：方向与规格一致（进程隔离、headless 优先、只读四工具、schema 文档先行），但**验收口径、命名与返回契约、headless 生命周期、配置/状态发现、schema 内容约束**五处必须先修订，否则 Phase 1 会“看起来通过、实际不满足规格”。

## 一、与规格冲突或风险最高的 5 个点

1. **验收可能绕过 MCP，且覆盖面不足。** 规格 Phase 1 验收是“Agent 能通过 MCP 列出文档与对象树”。计划第 6 节写“启动 MCP server（stdio）**或**使用 acceptance_phase1.py”，未限定该脚本必须作为 MCP stdio 客户端走 initialize/tools/list/tools/call；若它直连 TCP bridge，则验收无效。同时 Resources、错误负路径、backend 配置切换、并发串行化均未列入验收；第 4 步硬编码“FreeCAD 1.0.0”也不符合“读取本机版本”的精神，应断言与 bridge_ping 探测一致。

2. **工具命名与返回契约漂移。** 规格 Phase 1 点名 `ping/status/list_documents/inspect_document`，计划改为 `bridge_ping/bridge_status/document_list/document_inspect`。规格内部 §1.4 的 `domain_action` 与 Phase 1 裸名本有张力，计划却未做显式裁决和映射表。更严重的是 `document_inspect/document_list` 与 Phase 2 规格工具 `model_inspect/model_list`（“列出当前文档对象树”）语义重叠，无委托/别名/弃用决策。§1.4 要求 description 含输入 Schema、前置、返回、失败四要素，计划只在文档里写了，未成为 tools/list 的可验收项；§3.3 信封与差距分析“Phase 1 统一为 {ok,…,warnings,next_actions}”的承诺也未落实——bridge 返回缺 `next_actions/objects_*`，错误码 -32000..-32007 无分配表。

3. **headless 线程/进程生命周期未闭合且自相矛盾。** `freecadcmd` 执行脚本后通常退出，计划未定义主循环保活、优雅退出、状态写入时机；`--open` 参数能否被 freecadcmd 转发未实测。第 4 节“accept 线程只做 IO”与“主线程消费并返回”冲突：响应由谁写回 socket、写锁/出站队列未定义。MCP 侧串行化仅靠约定，未要求 server 内部锁/单飞（宿主可能并发 tools/call）。stdio 场景下 stdout 日志污染这一经典陷阱完全未提。

4. **后端配置与状态发现未成契约、平台单一。** 状态文件 `%APPDATA%` 与两个 `.ps1` 脚本是 Windows-only，与“干净 Python 3.11+ 环境可复现”的目标存在张力；GUI/headless 共用单一状态文件会互相覆盖；stale 状态、pid 存活校验、token 轮换/文件权限、端口占用、多实例策略均缺失。`config.py` 无字段、优先级、backend 切换语义，而 §1.2 要求“必须通过配置切换两种后端”，Phase 1 就应实现并测试，不能只靠风险节延期 GUI。

5. **Schema/Resources 是 Phase 1 交付，但内容与打包无约束。** 计划只列了三份 md 文件名和 URI，未承诺内容覆盖规格 §2 最小字段、语义选择器语法（`topmost_planar_face`、`hole:<name>:inner_cylindrical` 等）、枚举与“Phase 2/3/4 才支持”的状态标注。若发布占位文档或含裸边号的示例，直接违反 §3.1/§6。`docs/` 在 `src/` 外，未定义随 wheel 分发，安装态 resources/read 会失败；resource 的 mimeType/list/read 契约与验收缺失；“SDK 2.x”未钉具体包与版本，风险项不可执行。

## 二、Phase 1 验收前必须补齐的要求

- **MCP 端到端验收**：acceptance 脚本必须经 stdio 完成 initialize、tools/list、tools/call、resources/list、resources/read；保留真实 Agent/inspector 路径；禁止直连 bridge 充当验收。
- **tools/list 契约验收**：恰好 4 个只读工具；description 四要素齐全；inputSchema 注册；无 `script_execute`、无建模工具、示例中无裸 Face/Edge。
- **Resources 验收**：5 个 URI 可 list/read；schema 文档含 §2 最小字段、选择器语法、支持状态矩阵；安装态可读。
- **错误契约**：码表分配（建议 -32000 AUTH_FAILED、-32001 NO_DOCUMENT、-32002 NOT_FOUND、-32003 TIMEOUT、-32004 GUI_REQUIRED、-32005 PROTOCOL_MISMATCH、-32006 BUSY、-32007 UNSUPPORTED_VERSION）；error.data 含 suggestion/retryable；MCP isError 映射；traceback 只进日志，绝不外泄（§3.2）。
- **统一信封**：所有工具返回 ok/objects_created/objects_modified/warnings/next_actions/data；只读时 created/modified 为空数组；定义信封与 bridge 载荷的边界，避免双层包装。
- **配置与状态生命周期**：backend 字段与切换测试；跨平台路径规则或显式声明 Windows-only；按 backend 分文件或 instance_id；schema_version、pid 存活、过期清理、token 轮换与权限、端口占用处理。
- **headless 生命周期实测**：freecadcmd 参数转发、主循环、退出清理；GUI addon 的 commands.py 限定为 bridge 启停/状态白名单，防止 45 工具粒度回潮。
- **并发与 stdio 纪律**：server 内强制串行化测试；queue_depth 可观测；stdout 纯净测试；日志走 stderr。
- **测试分层**：fake bridge 单测（不 import FreeCAD）、真实 freecadcmd 集成测试标记与跳过条件、prototype 排除收集；夹具应含 App::Part/Body/Sketch 以覆盖 tree 与非形状对象 null 规则。
- **文档与报告**：bridge-contract.md 补齐帧/auth/版本协商/方法字段表/错误/状态/线程/生命周期/引用语法/tree/字段白名单/capabilities；PHASE_1_REPORT 必含规格 §7 四节（工具清单、验收命令、已知限制、下一 Phase 前置）；README 给出 headless 启动与 bridge 安装/宏方式。
- **探测补全**：FreeCAD 内嵌 Python 版本与平台、freecadcmd 路径、Assembly solver/grounded helper 签名、TechDraw headless 导出能力；定义 `assembly_available` 判定口径；预留 GUI_REQUIRED 与 Phase 3 fallback 标注。
- **打包**：requires-python>=3.11、MCP SDK 钉版、console entry point、docs 与 bridge 脚本分发方式、prototype 排除。
- **负路径验收**：空文档列表返回空数组、NO_DOCUMENT、NOT_FOUND、AUTH_FAILED、bridge 不可达、超时，均返回结构化错误与 next_actions。

## 三、具体修正建议

**文件结构**
- 客户端子包 `src/freecad_ai_mcp/bridge/` 改名为 `bridge_client/`（或 `rpc/`），与根 `bridge/`（FreeCAD 侧）消歧。
- protocol 单一来源：以客户端 protocol.py 为规范，addon 侧经安装脚本同步或共享常量模块，并加双向契约 fixture 测试，消除两份 protocol.py 漂移。
- 新增 errors.py（码表）、envelope.py、tool_descriptions.py（四要素模板）；server.py 内置串行化锁。
- `bridge/FreeCADMCPBridge/commands.py` Phase 1 仅 bridge 控制命令；headless_bridge.py 明确 sys.path 引导与主循环；可考虑 addon/ 与 headless/ 命名。
- docs/schemas/ 三份文档嵌入 JSON Schema（draft 2020-12）、选择器语法、枚举、支持状态矩阵、示例；新增 docs/PROBE_REPORT.md 记录 Python/平台/TechDraw/Assembly solver 实测。
- scripts/ 增加跨平台 Python 启动器与 MCP stdio 验收客户端；acceptance_phase1.py 改为 MCP 客户端；examples/phase1_read_only.py  likewise 走 MCP 而非直连。
- tests/ 增加 test_resources、test_errors、test_serialization、test_state_discovery、标记式 headless 集成测试与 fixtures；pyproject 将 docs/bridge 作为 package data 或 force-include，排除 prototype，钉 SDK 版本，提供 entry point。

**bridge 契约**
- 帧与 auth：NDJSON 单行一请求、最大帧长；auth 定义为 JSON-RPC 方法 auth{token,protocol}，成功响应含 protocol/backend/capabilities，失败返回码表错误并关闭，设 auth 超时。
- 版本协商：state.protocol 与 auth/ping 比对，不一致返回 PROTOCOL_MISMATCH 与升级建议。
- 方法命名：建议 bridge 方法对齐规格 `ping/status/list_documents/inspect_document`；若保留现名，契约必须给出“规格名 ↔ bridge 方法 ↔ MCP 工具”三列映射。精确定义 status.documents 是计数还是数组。
- 字段表：document 标识用 Name（Label 仅展示、可重复）；inspect 对象字段白名单 name/label/type/visibility/shape_valid/topology 计数，非形状对象计数为 null；tree 节点基于 Group/OutList，含 children/link 并防环；禁止 raw property dump。
- 状态文件：跨平台路径规则；按 backend 分文件；增加 schema_version/python_version/platform/capabilities（assembly{available,solver,joint_helper}、techdraw{pdf_requires_gui}）；监听成功后写入、退出清理、token 轮换与 0600。
- 线程模型修正：每连接 IO 线程读帧入队（request_id,conn,payload）；worker（headless 主循环/GUI QTimer）执行后将响应交出站队列，**仅 IO 线程写 socket**；队列上限与 BUSY；关闭哨兵；headless 主循环带超时 poll 保活；写明单连接或逐连接 auth 策略。
- 生命周期：实测 freecadcmd 参数转发；端口 0 自动分配并记录；客户端以 pid+ping 检测 stale；只读幂等允许重试一次；定义重连策略。
- `assembly_available` 判定：import Assembly + 临时文档创建 AssemblyObject/JointGroup + solver 方法存在性，用后清理；按 backend 分别探测；预留 Phase 3 fallback 标注与 Phase 4 GUI_REQUIRED。

**MCP 工具契约**
- 命名裁决写入契约与报告：保留 domain_action 四名并给出规格映射；明确 document_* 为会话/文档级，Phase 2 model_list/model_inspect 为零件级（含参数），定义委托/别名/弃用策略，避免重复工具。
- description 四要素强制模板；失败模式列错误码；next_actions 给可操作建议（NO_DOCUMENT→打开文档/夹具命令；CONNECTION→启动 bridge 命令）。
- 所有工具统一信封；错误转 isError=true 加结构化 error{code,message,suggestion}；禁止 stdout 日志。
- document_inspect：document 可选且为 Name；先本地类型校验再调 bridge；空文档 objects=[]；无活动 NO_DOCUMENT、不存在 NOT_FOUND；任何位置（含示例）不出现 Face/Edge 编号；预留 PartObjectRef 语法（如 文档名:对象名）供 Phase 2。
- bridge_ping/status 无输入；status 增加 capabilities 与 queue_depth；ping 的 assembly_available 附判定口径。
- 串行化在 server 内强制（asyncio.Lock/单飞），宿主并发安全并测试。
- Resources：固定 URI/mimeType(text/markdown)/name/description；实现并测试 list/read；docs 随包分发；schema 文档标注支持状态；可选 prompt 引导“先读 schema”，非必须。
- 配置：backend 选择状态文件/端点；Phase 1 MCP server 不负责拉起 FreeCAD，采用懒连接——bridge 缺席时 tools/list 仍可用，工具返回结构化错误而非启动崩溃。

## 四、差距分析中可能错误或遗漏之处

**可能错误/不严谨**
- “MCP Resources API 在 SDK 2.x 有变化”表述含糊：官方 mcp SDK 与 FastMCP 2.x 易混，应钉具体包+版本再探签名，否则该风险项不可执行。
- Assembly 探测结论方向正确但不完整：未给出 plane_coincident/axial 到真实 JointType 的映射设计（1.0 无同名类型，可能需 Distance/Parallel/Cylindrical/Revolute 组合或回退），未记录 solver 调用与 grounded helper 签名；`assembly_available` 布尔过度简化，且未说明探测在 headless 还是 GUI 环境完成。
- “Phase 1 统一为 {ok,…,warnings,next_actions}”与计划 bridge 返回不一致，差距分析自身未定义信封与错误码，承诺存在落空风险。

**遗漏**
- 工具命名映射与 document_*/model_* 语义重叠未分析。
- TechDraw headless PDF 导出能力未探测；§1.2“需要 GUI 时明确报错”未转化为 Phase 1 capabilities 字段与错误码预留。
- 规格要求的 Assembly 回退路径（App::Part+Placement 确定性求解并在返回注明 fallback）完全未提。
- FreeCAD 内嵌 Python 版本、平台、freecadcmd 路径与参数行为未记录，“版本敏感”只停留在口号。
- 跨平台状态发现、双后端/多实例冲突、stale/token 生命周期未分析；只处理了与原型目录的冲突。
- MCP stdio stdout 纪律、server 侧强制串行化、宿主并发未分析。
- bridge 脚本与 docs 的打包分发、protocol 双份漂移、prototype 测试排除机制未分析。
- GUI addon Phase 1 命令范围未约束，存在低层工具粒度回潮风险。
- PHASE_N_REPORT 四节内容、§1.4 description 四要素、Resources 验收、负路径验收均未列入。
- 可复用资产中的“超时/重连”未转化为 MCP 侧契约（懒连接、幂等重试、重连语义）。

建议：先按上述修订计划与 bridge-contract.md，再进入实现；Phase 1 报告必须把命名裁决、headless 生命周期实测、TechDraw/Assembly 能力探测结果列为“已知限制/下一 Phase 前置”，供 Phase 2–4 直接消费。

## 推理摘要（前 1500 字）

```text
Let me carefully analyze this task. I'm an independent architecture reviewer for the FreeCAD MCP server project. I need to review the Phase 1 plan strictly against the specification. The user wants:

1. Top 5 points in Phase 1 plan that conflict with spec or highest risk
2. Missing requirements that must be filled before Phase 1 acceptance
3. Concrete correction suggestions for file structure, bridge contract, MCP tool contract
4. Possible errors or omissions in the gap analysis

Let me go through the spec carefully and compare with the Phase 1 plan.

**Spec key points:**

Section 0: Final deliverable — pluggable, reproducible Python package; MCP server (stdio preferred); coarse-grained semantic tools; three subdomains; no GUI automation; clean environment startup via pyproject.toml + README one command.

Section 1.1: Process isolation — bridge mode, MCP server thin client, local TCP or XML-RPC, bridge executes in FreeCAD's Python interpreter, returns structured JSON.

Section 1.2: Dual mode — GUI or headless (freecadcmd), config switch, headless default. TechDraw PDF export may need GUI Qt scene; bridge should give clear error, not silent failure.

Section 1.3: Thread safety — GUI mode: all writes serialized; operation queue inside bridge, MCP requests enqueued, single worker thread consumes. No concurrent calls to bridge at MCP layer.

Section 1.4: Tool design — each tool semantically complete; `domain_action` namespace naming (e.g., `model_create`, `assembly_add_joint`, `d
```
