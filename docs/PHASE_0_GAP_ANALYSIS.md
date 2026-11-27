# Phase 0 — 差距分析（规格 vs 原型）

原型位于 `prototype/`，是在收到架构规格之前完成的 MVP。它保留为参考资产，不作为 Phase 1 交付物。

## 1. 规格要求与原型现状

| 规格要求 | 原型现状 | Phase 1 处理 |
|---|---|---|
| 进程隔离：MCP server 不 import FreeCAD | 已做到：独立 Python 包 + TCP 客户端 | 保留思路，重构为 `src/freecad_ai_mcp/bridge/` |
| headless 优先，GUI 可选，配置切换 | 有 GUI addon、`headless_bridge.py`、`qt_bridge.py`，但没有统一后端概念 | 保留两种入口；新增 `backend` 字段与状态文件；headless 为默认 |
| GUI 写操作串行化 | 已有 QTimer 主线程队列 | 保留队列模型；Phase 1 只读也走同一队列 |
| 语义化 `domain_action` 工具 | 45 个工具，偏底层（primitive/pad/fillet/edge index） | Phase 1 只保留 4 个只读工具；Phase 2 起重做为声明式工具 |
| 声明式 FeatureSpec + 编译器 | 无 | Phase 2 |
| 声明式 AssemblySpec | 无 | Phase 3；本机 Assembly API 已探测 |
| 声明式 DrawingSpec / TechDraw | 只有截图工具 | Phase 4 |
| Schema 文档 + MCP Resources | 无 | Phase 1 建立 `docs/schemas/` 与 Resources 机制 |
| 语义选择器（禁止裸 Face/Edge） | fillet 直接使用 1-based 边号 | 从 Phase 1 对外契约中移除；Phase 2 实现语义选择器 |
| 结构化状态返回 | 部分操作返回对象摘要，但形状不统一 | Phase 1 统一为 `{ok, ..., warnings, next_actions}` |
| 受限 `script_execute` 逃生舱 | 无 | 不实现；Phase 5 再评估，必须要求理由 |
| 每 Phase 报告 | 无 | Phase 1 起输出 `docs/PHASE_N_REPORT.md` |
| 一条命令启动 | 需要手动 venv + addon 安装 | Phase 1 提供可复现步骤；Phase 5 收敛为一条命令 |

## 2. 可复用资产

- TCP NDJSON JSON-RPC 协议、token 认证、状态文件发现。
- GUI QTimer 主线程调度器与 headless 队列思想。
- 桥接客户端超时/重连/错误映射。
- FreeCAD API 探针用于版本、文档、对象、PartDesign、Export、Assembly 的实测结果。
- pytest 结构、CI 配置、安装脚本思路。

## 3. Phase 1 明确不做

- 不实现 `model_create/modify`、`assembly_*`、`drawing_*`。
- 不暴露任何裸拓扑索引作为输入。
- 不实现 `script_execute`。
- 不生成 FeatureSpec/AssemblySpec/DrawingSpec 的编译器；只建立 schema 文档与 Resources 通道。
- 不依赖 GUI 自动点击。

## 4. 本机 FreeCAD / Assembly 探测结果

- FreeCAD：`1.0.0`（Rev 39109）。
- `Assembly` Python 模块可用（`AssemblyApp`）。
- `Assembly::AssemblyObject`、`Assembly::JointGroup` 可以作为文档对象创建。
- `Assembly::GroundedJoint`、`Assembly::PlaneCoincident`、`Assembly::Axial` **不是**可直接 `addObject` 的类型；原生实现是 `JointGroup` 内的 `App::FeaturePython` joint，通过 `JointObject.Joint` 设置 `JointType`（如 `Fixed`、`Revolute`、`Cylindrical`、`Distance` 等）。
- Phase 3 需要把声明式 mate 映射到真实的 `JointType` / grounded joint 辅助函数，而不是假设存在同名对象类型。

## 5. Phase 1 的结构性修正

- 根目录重建为规格要求的结构：`src/`、`bridge/`、`docs/schemas/`、`tests/`、`examples/`。
- 原型整体移动到 `prototype/`，不参与安装与测试。
- MCP server 只注册只读工具，避免 LLM 在 Phase 1 就依赖低层建模 API。
- 新增 `docs/bridge-contract.md` 作为 MCP 与 bridge 的唯一契约。
- 新增 MCP Resources，暴露架构规格、bridge 契约与三个子域 schema 文档。
