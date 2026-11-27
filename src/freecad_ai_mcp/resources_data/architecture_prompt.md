# FreeCAD AI 操作层 MCP Server — 架构设计规格

> 本文件是项目架构的原始 prompt，作为实现与评审的唯一规格来源。
> 原型代码位于 `prototype/`，仅作参考，不是交付物。

## 0. 角色与最终交付物

你是一名 AI–CAD 集成工程师。你的任务是实现一个 MCP（Model Context Protocol）服务器，作为 LLM Agent 与 FreeCAD 之间的结构化操作层。

最终交付物是一个 **可插拔、可复现的 Python 包**，满足：

- 以 MCP server 形式暴露 FreeCAD 能力（stdio 或 SSE 传输均可，优先 stdio）；
- 提供粗粒度、语义化的工具集，而非对 FreeCAD Python API 的逐行封装；
- 支持声明式特征建模、声明式装配与声明式出图三个子域；
- 不依赖任何 GUI 自动点击，全部通过 FreeCAD 的 Python API 完成；
- 在一个干净环境中可通过 `pyproject.toml` + README 一条命令启动。

不要试图实现“万能 Python 执行”作为主路径。可以保留一个受限的 `script_execute` 逃生舱，但核心能力必须通过声明式 Schema → 编译器 → FreeCAD API 调用的确定性链路完成。

## 1. 架构约束（必须遵守）

### 1.1 进程隔离

FreeCAD 的 Python 模块体积大且对 Python 版本敏感，不要将 FreeCAD 直接 import 进 MCP server 进程。采用 **桥接模式**：MCP server 作为“瘦客户端”，通过本地 TCP 或 XML-RPC 与运行在 FreeCAD 侧的一个轻量 bridge 通信。bridge 负责在 FreeCAD 的 Python 解释器内执行指令并返回结构化 JSON。

### 1.2 双模式支持

FreeCAD 可以以 GUI 模式或 headless 模式（`freecadcmd`）运行。你的 MCP server 必须通过配置切换两种后端，**headless 优先作为默认路径**。TechDraw 的 PDF 导出在部分版本中需要 GUI 的 Qt 场景，此时 bridge 应能给出明确错误，而非静默失败。

### 1.3 线程安全

如果选择 GUI 模式，所有对 FreeCAD 文档的写操作必须串行化。参考现有实现的做法：bridge 内部维护一个操作队列，MCP 请求入队，由单一工作线程消费。不要在 MCP 层并发调用 bridge。

### 1.4 工具设计原则

每个 MCP tool 对应一个语义完整的操作，不是对 `Part.makeBox` 或 `doc.addObject` 的一对一映射。工具名使用 `domain_action` 命名空间（如 `model_create`, `assembly_add_joint`, `drawing_export_pdf`）。工具的 description 必须写明：输入 Schema、前置条件（需要哪些对象已存在）、返回结构、典型失败模式。

## 2. 工具集契约（三子域）

### 2.1 声明式特征建模

**Schema 设计。** 定义一个 `FeatureSpec` JSON Schema，作为“一个零件的声明式定义”。它至少包含：

```json
{
  "name": "string",
  "type": "prismatic | revolved | lofted | boolean | fillet | chamfer",
  "parameters": {"length": "number", "width": "number", "height": "number", "...": "..."},
  "base_plane": "XY | XZ | YZ | {origin, normal}",
  "operations": [
    {"op": "pad", "sketch": "SketchRef", "length": "number"},
    {"op": "pocket", "sketch": "SketchRef", "depth": "number"},
    {"op": "fillet", "edges": "EdgeSelector", "radius": "number"}
  ],
  "output": "PartObjectRef"
}
```

关键设计点：`EdgeSelector` 和 `SketchRef` 必须是**语义选择器**，不是拓扑索引。FreeCAD 的 face/edge 编号在模型重建后不稳定，声明式层不能暴露裸 `Face6` / `Vertex5` 给 LLM。使用 `"topmost_planar_face"`, `"all_vertical_edges_of_hole"`, `"hole:mount_hole:inner_cylindrical"` 这类可解析的语义引用。你的编译器负责将其解析为当前拓扑上的实际对象。

**工具：**

| 工具名 | 职责 |
|---|---|
| `model_create` | 接受一个 `FeatureSpec`，返回创建的 `PartObjectRef` 及验证结果 |
| `model_modify` | 接受 `PartObjectRef` + 参数 patch，增量更新，触发 recompute |
| `model_inspect` | 返回一个零件或文档的结构化摘要（名称、类型、参数、拓扑计数、是否有效） |
| `model_list` | 列出当前文档中的对象树，供 Agent 在调用前感知状态 |

实现参考：FreeCAD 的 Part 模块封装 OpenCASCADE，提供 B-Rep 实体建模能力。`FeaturePython` 对象可用于构建自定义参数化对象，但作为 MCP 层，你不需要让 LLM 写 `FeaturePython` 类；你把 `FeatureSpec` 编译为标准 `Part::Feature` / PartDesign 对象图即可。

### 2.2 声明式装配

**Schema 设计。** `AssemblySpec`：

```json
{
  "name": "string",
  "parts": [
    {"ref": "PartObjectRef", "grounded": true},
    {"ref": "PartObjectRef", "grounded": false}
  ],
  "mates": [
    {"type": "plane_coincident", "a": "partA:top_face", "b": "partB:bottom_face", "reverse": false},
    {"type": "axial", "a": "partA:hole_axis", "b": "partB:pin_axis"},
    {"type": "distance", "a": "partA:face", "b": "partB:face", "value": 5.0}
  ]
}
```

装配的核心价值在于消除坐标计算。LLM 不应该被要求输出 placement 矩阵；它声明“谁和谁以什么关系连接”，由编译器求解并设置 placement。FreeCAD 1.0+ 内置 Assembly 工作台提供了 joint 机制；如果目标环境是 1.0+，优先编译到原生 `Assembly::AssemblyObject` + `GroundedJoint / PlaneCoincident / Axial` 等 joint 类型。如果内置 Assembly 不可用，回退到基于 `App::Part + Placement` 的确定性求解，并在返回中注明 fallback 路径。

**工具：**

| 工具名 | 职责 |
|---|---|
| `assembly_create` | 接受 `AssemblySpec`，创建装配容器与 grounded part |
| `assembly_add_mate` | 追加一个 mate 声明，执行求解，返回 placement 变化 |
| `assembly_solve` | 显式触发一次约束求解，返回每个 part 的最终 placement 与求解状态 |
| `assembly_inspect` | 返回装配树、joint 列表、各 part 的 placement 摘要 |

### 2.3 声明式出图

**Schema 设计。** `DrawingSpec`：

```json
{
  "source": "PartObjectRef | AssemblyObjectRef",
  "template": "A4_landscape | A3_landscape | ...",
  "views": [
    {"type": "front", "position": "auto"},
    {"type": "top", "position": "auto"},
    {"type": "right", "position": "auto"}
  ],
  "scale": "auto | 1:1 | 1:2 | 2:1",
  "dimensions": "auto | none | explicit",
  "output": {"format": "pdf | svg | dxf", "path": "string"}
}
```

`scale: "auto"` 应实现基于包围盒的 ISO 5455 比例选择逻辑。`dimensions: "auto"` 对于简单零件（如轴、板、孔）是可实现的；对于复杂零件，返回 `"dimensioning": "partial"` 并列出已施加的尺寸与未覆盖的特征，不要伪造完整标注。

**工具：**

| 工具名 | 职责 |
|---|---|
| `drawing_create` | 接受 `DrawingSpec`，在文档中创建 TechDraw 页面与视图 |
| `drawing_export` | 将指定页面导出为 PDF / SVG / DXF |
| `drawing_inspect` | 返回页面列表、视图列表、比例、输出文件路径 |

## 3. 声明式层的编译原则

### 3.1 Schema 先行，工具调用后行

每个子域的 JSON Schema 必须以独立 Markdown 文档形式存放在 `docs/schemas/` 下，并作为 **MCP Resources** 暴露给 Agent。LLM 在生成声明之前应先读取对应 schema，避免字段名幻觉。

### 3.2 验证先于执行

在 bridge 执行任何 FreeCAD API 调用之前，编译器应完成：Schema 校验 → 语义选择器解析 → 几何可行性检查（如 fillet 半径是否小于相邻边长度）→ 返回结构化错误或继续执行。错误消息应包含可操作的修正建议，而非 FreeCAD 的原始 traceback。

### 3.3 返回结构化状态

每个写操作的工具返回 JSON，至少包含：

```json
{
  "ok": true,
  "objects_created": ["PartObjectRef"],
  "objects_modified": ["PartObjectRef"],
  "warnings": [],
  "next_actions": ["可选：建议 Agent 接下来可以调用的工具"]
}
```

不要返回大段 Python 代码或原始 FreeCAD 属性 dump。

## 4. 分阶段实施顺序（严格按此推进）

### Phase 1：桥接与只读能力（先跑通链路）

实现 FreeCAD bridge（headless 优先），提供 `ping`, `status`, `list_documents`, `inspect_document`。

实现 MCP server 的 stdio 传输，注册上述只读工具。

验收：Agent 能通过 MCP 列出当前 FreeCAD 会话中的文档与对象树。

### Phase 2：声明式特征建模最小闭环

实现 `FeatureSpec` Schema 与编译器，仅支持 `prismatic` 类型（box + pad/pocket + 可选 fillet）。

实现 `model_create`, `model_inspect`, `model_list`。

验收：给 Agent 一句自然语言（如“创建一个 100×60×12 的板，中心一个 Ø8.5 通孔”），Agent 能自行生成 `FeatureSpec`、调用 `model_create`、`model_inspect` 返回有效 B-Rep 实体。

### Phase 3：声明式装配

实现 `AssemblySpec` 与至少 `plane_coincident` + `axial` 两种 mate。

编译到 FreeCAD 1.0+ 原生 Assembly joint；如环境不支持，回退到确定性 placement 求解。

验收：两个零件通过声明式 mate 完成装配，`assembly_inspect` 返回正确 placement。

### Phase 4：声明式出图

实现 `DrawingSpec`，支持三视图自动布局、ISO 比例自动选择、PDF 导出。

验收：对一个 Phase 2 创建的零件，`drawing_create` + `drawing_export` 生成可打开的 PDF，视图比例落在 ISO 5455 系列内。

### Phase 5：打包与可复现

提供 `pyproject.toml`、`README.md`、`examples/`（至少三个完整调用示例）。

bridge 的安装方式必须文档化：如何将 bridge 脚本放入 FreeCAD 的 `Mod/` 或作为启动宏。

验收：在一个从未安装过 FreeCAD MCP 的干净 Python 3.11+ 环境中，按 README 步骤可在 15 分钟内启动并完成一次 `model_create`。

## 5. 关键参考仓库

阅读其架构，但不要复制其工具粒度：

- `spkane/freecad-addon-robust-mcp-server` 的 `architecture-detailed.md`：桥接设计、headless vs GUI、MCP Resources/Prompts 的用法。
- `seansackowitz/mcp-freecad`：~70 个单操作工具的命名空间组织方式，以及“截图仅作为显式工具”的 token 控制策略。
- `maowiz/step2pdf`：TechDraw 自动出图的几何分析 → 视图布局 → ISO 比例 → 规则化尺寸的完整 pipeline。
- `samlpy`：声明式装配的语义 mate 设计（`asm.connect(face, port, mate_type)`），以及“零坐标”哲学。
- `vul-os/kerf`：JSON Schema 作为 LLM 唯一编辑界面、schema 文档先行、写操作必须通过 tool call 的设计原则。

注意：上述仓库各有侧重，你的差异化在于把**声明式 Schema + 编译器**作为第一等公民，而不是暴露大量低层 API 让 LLM 自由组合。

## 6. 硬性禁止事项

- 禁止将 FreeCAD 的 GUI 自动化（`pyautogui`、键盘模拟、窗口句柄操作）作为任何路径的实现方式。
- 禁止在 MCP tool 的 description 中暴露裸拓扑索引（`Face6`, `Edge12`）作为推荐输入；语义选择器是唯一对外契约。
- 禁止让 `script_execute` 成为主路径。它只能作为显式的逃生舱工具，且其 schema 必须要求 Agent 说明“为什么现有结构化工具无法完成此操作”。
- 禁止在 `drawing_create` 中对复杂零件伪造完整尺寸标注；返回 `"dimensioning": "partial"` 并列出未覆盖特征是可接受的，虚假的“完整出图”是不可接受的。

## 7. 启动指令

从 Phase 1 开始。先阅读本机 FreeCAD 版本（`FreeCAD.Version()`），确认 1.0+ 原生 Assembly 是否可用，然后建立仓库骨架、bridge 契约文档和第一个只读 MCP 工具。每完成一个 Phase，输出一份 `PHASE_N_REPORT.md`，包含：已实现工具清单、验收命令、已知限制、下一 Phase 的前置条件。不要跳过 Phase 1 直接写建模编译器。

这份提示词的核心策略是：用架构约束替代“帮我写代码”的模糊指令。Agent 拿到它之后，不需要猜测“应该做成什么样”，只需要按 Phase 顺序填充实现。如果某个 Phase 的验收遇到具体障碍（例如 FreeCAD 版本差异导致 Assembly API 不可用），可以带着 Phase 报告回来讨论回退方案。
