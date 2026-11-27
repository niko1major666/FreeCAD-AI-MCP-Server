# Phase 1 Report — 桥接与只读能力

## 1. 结论

Phase 1 完成。MCP stdio 客户端已能完成 `initialize → tools/list → tools/call → resources/list → resources/read`，并通过真实的 FreeCAD 1.0.0 headless bridge 读取文档与对象树。

- 验收脚本：`scripts/acceptance_phase1.py`
- 最后一行：`PHASE1_ACCEPTANCE_OK`
- 单元测试：`15 passed`

## 2. 已实现工具

| 规格 Phase 1 | MCP 工具 | bridge 方法 | 输入 | 返回（信封 `data`） |
|---|---|---|---|---|
| `ping` | `bridge_ping` | `bridge.ping` | 无 | backend、FreeCAD 版本、GUI、Assembly 可用性、protocol |
| `status` | `bridge_status` | `bridge.status` | 无 | pid、文档数、活动文档、队列深度、backend、Assembly |
| `list_documents` | `document_list` | `documents.list` | 无 | documents[]、active |
| `inspect_document` | `document_inspect` | `documents.inspect` | `document?`、`include_shape?` | document、objects[]、tree[] |

所有 MCP 工具返回统一信封：

```json
{"ok": true, "objects_created": [], "objects_modified": [], "warnings": [], "next_actions": [], "data": {}}
```

错误通过 MCP `isError` / `MCPError` 返回，`data` 含 `suggestion` 与 `retryable`。

### MCP Resources

| URI | 内容 | 打包 |
|---|---|---|
| `docs://architecture-prompt` | 架构规格 | `resources_data/architecture_prompt.md` |
| `docs://bridge-contract` | bridge 契约 | `resources_data/bridge_contract.md` |
| `schema://feature` | FeatureSpec | `resources_data/feature_spec.md` |
| `schema://assembly` | AssemblySpec | `resources_data/assembly_spec.md` |
| `schema://drawing` | DrawingSpec | `resources_data/drawing_spec.md` |

`resources.py` 优先读取仓库 `docs/`，安装态回退到 `importlib.resources` 的打包副本；`test_packaged_resources_exist` 覆盖。

## 3. 验收命令与结果

```powershell
cd D:\cline桌面端\FreeCAD-AI-MCP-Server
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\acceptance_phase1.py
```

验收脚本会：

1. 用 `freecadcmd` 生成 `Phase1Sample.FCStd`（Box + MountHole）；
2. 以环境变量（`FREECAD_MCP_OPEN` / `FREECAD_MCP_STATE_DIR`）启动 headless bridge；
3. 通过 **MCP stdio 客户端**完成 initialize、tools/list、tools/call、resources/list、resources/read；
4. 断言 4 个工具、5 个 Resources、FreeCAD 1.0.0、文档/对象存在、Box 形状有效；
5. 停止 bridge。

关键结果：

- `bridge_ping`：backend=headless、FreeCAD 1.0.0、assembly_available=true；
- `bridge_status`：documents=1、active=Phase1Sample、queue_depth=0；
- `document_list`：Phase1Sample；
- `document_inspect`：Box 有效，1 solid / 6 faces / 12 edges / 8 vertices，volume=72000；
- `PHASE1_ACCEPTANCE_OK`。

## 4. 命名裁决

Phase 1 采用 `domain_action`（`bridge_*` / `document_*`），与规格 §1.4 一致；同时保留规格短名映射（见 `docs/bridge-contract.md` 第 5 节）。

`document_list` / `document_inspect` 是**文档级只读**工具；Phase 2 的 `model_list` / `model_inspect` 是**零件级**工具，可委托文档检查结果，但不暴露低层 `addObject` / `makeBox` 映射。

## 5. 本机 FreeCAD / Assembly 探测

- FreeCAD：`1.0.0`（Rev 39109），内置 Python `3.11.10`。
- `Assembly` 模块可用（`AssemblyApp`）。
- `Assembly::AssemblyObject`、`Assembly::JointGroup` 可以作为文档对象创建。
- `Assembly::GroundedJoint`、`Assembly::PlaneCoincident`、`Assembly::Axial` **不是**可直接 `addObject` 的类型；原生 joint 是 `JointGroup` 内的 `App::FeaturePython`，通过 `JointObject.Joint` 设置 `JointType`（`Fixed`、`Revolute`、`Cylindrical`、`Distance` 等）。
- `assembly_available` 当前定义为 `import Assembly` 成功；Phase 3 会增加 solver/grounded helper 的深度探测。
- TechDraw PDF 的 headless 能力与 GUI 依赖留到 Phase 4 实测；错误码 `GUI_REQUIRED` 已预留。

## 6. Qwen4-Max 独立评审与吸收

评审文件：`docs/QWEN_REVIEW_PHASE1_PLAN.md`（`qwen4-max`，`xhigh`，约 266s，20574 reasoning tokens）。

已吸收：

- 验收改为**真实 MCP stdio 客户端**，不再以直连 bridge 代替；
- 统一工具信封（`ok/objects_created/objects_modified/warnings/next_actions/data`）；
- Resources 随包分发，并测试 list/read；
- 工具命名映射表与 `document_*` / `model_*` 语义裁决；
- 错误增加 `suggestion` / `retryable`，traceback 只进 bridge 日志；
- headless 生命周期修复：`main()` 顶层调用、`parse_known_args`、相对脚本路径、环境变量传参、队列主循环、退出清理；
- 负路径/错误映射测试、信封测试、Resources 测试；
- 文档补齐 bridge 契约、验收命令、已知限制、下一 Phase 前置。

明确延期（Phase 1 单实例假设，写入已知限制）：

- 按 backend 分状态文件、多实例/端口冲突、stale pid 校验、token 轮换与 0600 权限；
- 跨平台启动器（当前 Windows-first，Python 入口与 headless 命令可移植）；
- server 侧显式 `asyncio.Lock`（当前 `FreeCADBridge.call` 已用 `threading.Lock` 串行化；Phase 2 写操作前再加单飞测试）；
- TechDraw headless PDF 深度探测（Phase 4）；
- Assembly solver/grounded helper 签名与回退（Phase 3）；
- GUI addon 的自动化端到端测试（headless 是默认验收路径；GUI workbench 代码已提供）。

## 7. 已知限制

- Windows-first：安装/启动脚本为 `.ps1`；核心 Python 包与 bridge 代码跨平台。
- 单一 bridge 实例与单一状态文件；同时运行 GUI/headless 会互相覆盖状态。
- `document_inspect` 的拓扑统计在大型文档上可能较慢；Phase 2 会增加按需/缓存策略。
- 只读 Phase 1 不返回 `FeatureSpec` 编译结果；Schema 文档先行为 Phase 2 准备。
- 没有 `script_execute`；Phase 5 才评估受限逃生舱，且必须要求理由。
- GUI addon 的写队列已经存在，但 Phase 1 只暴露只读操作。

## 8. 下一 Phase 前置条件

- 选择 JSON Schema 校验实现（`jsonschema` 已是 `mcp` 依赖，可直接用）。
- 实现语义选择器解析器（`topmost_planar_face`、`hole:<name>:inner_cylindrical` 等）与 PartDesign 编译。
- `model_create/model_modify/model_inspect/model_list` 使用统一信封，写操作填充 `objects_created/objects_modified`。
- 增加 `App::Part/Body/Sketch` 夹具，覆盖 tree 与非形状对象 `shape=null` 规则。
- Phase 2 验收：100×60×12 板 + Ø8.5 通孔，`model_inspect` 返回有效 B-Rep。
