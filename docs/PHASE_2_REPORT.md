# Phase 2 Report — FeatureSpec prismatic 编译器与建模工具

## 1. 结论

Phase 2 完成：LLM 只需给出 `FeatureSpec`（含 `sketches`），`model_create` 在服务端完成
Schema 校验 → 语义选择器解析 → 几何可行性检查 → 生成 bridge payload，headless bridge 用
PartDesign 构建 Body/Sketch/Pad/Pocket/Fillet/Chamfer，`model_inspect` 返回有效 B-Rep。

- 单元测试：`python -m pytest -q` → 72 passed（Phase 1 的 15 个仍然通过）
- 验收：`scripts/acceptance_phase2.py` 最后一行 `PHASE_2_ACCEPTANCE_OK`（exit 0）
- 实测零件：`mounting_plate`，faces=7、edges=15、vertices=10、
  volume=71319.059792 mm³、bbox x[-50,50] y[-30,30] z[0,12]

## 2. 已实现工具

| MCP 工具 | bridge 方法 | 输入 | 返回（信封 `data`） |
|---|---|---|---|
| `model_create` | `model.create` | `spec`（FeatureSpec）、`document?`、`dry_run?` | document、object、shape、valid、sketches、features、selectors、warnings |
| `model_inspect` | `model.inspect` | `object?`、`document?`、`include_shape?` | document、model{shape, features, selectors} |
| `model_list` | `model.list` | `document?`、`include_shape?` | document、objects[]（含 `role`）、tree、active |

- 三个工具复用 Phase 1 信封；写操作填充 `objects_created`（文档名以 `document:<Name>` 前缀区分，
  其余为 FreeCAD 对象 Name），读操作返回空数组。
- 工具 description 均写明 Input / Preconditions / Returns / Typical failures，且不出现裸
  Face/Edge 索引；`test_model_tools.py::test_model_tool_descriptions_document_contract` 守护。

## 3. 编译器（`src/freecad_ai_mcp/compiler/`，不 import FreeCAD）

| 模块 | 职责 |
|---|---|
| `schema.py` | 加载 `docs/schemas/feature_spec.json`（打包回退 `resources_data/`），`jsonschema` Draft2020-12 校验 |
| `selectors.py` | 选择器语法解析 + 存在性解析；错误带 `code`/`hint`/`available_selectors` |
| `feasibility.py` | 参数范围、pad 先行、pocket 深度、孔是否在轮廓内/贴边、fillet/chamfer 尺寸、约束一致性 |
| `plan.py` | 归一化 plan + `payload()`（bridge 只执行 payload） |

错误码（MCP `isError`，`data.code`）：`SCHEMA_INVALID`、`UNSUPPORTED_TYPE`、`UNSUPPORTED_PLANE`、
`DUPLICATE_SKETCH_NAME`、`SELECTOR_SYNTAX`、`SELECTOR_NOT_FOUND`、`SELECTOR_WRONG_TYPE`、
`GEOMETRY_INFEASIBLE`（`data.details` 列出全部可行性错误）。

## 4. 验收命令与结果

```powershell
cd D:\cline桌面端\FreeCAD-AI-MCP-Server
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\acceptance_phase2.py
```

提交：`f5c4f11`；CI：`46151048374` success（https://github.com/niko1major666/FreeCAD-AI-MCP-Server/actions/runs/46151048374）。

脚本流程：临时工作目录 + 临时状态目录启动 `freecadcmd bridge/headless_bridge.py`（不预开文档）→
MCP stdio 客户端 `initialize` → `tools/list`（断言 7 个工具）→ `model_create`（100×60×12 板 +
Ø8.5 通孔）→ `model_inspect`（valid、solids=1、faces≥7、edges≥12、体积≈71319、bbox 100×60×12、
selectors 含 `hole:center_hole:inner_cylindrical`）→ `model_list` → 负路径（未声明草图返回错误）→
`PHASE_2_ACCEPTANCE_OK` → 终止 bridge。

## 5. 已知限制

- 只有 `type="prismatic"`；revolved / lofted / boolean 返回 `UNSUPPORTED_TYPE`。
- 草图原语只有 `circle` 与 `rectangle`；`constraints` 中的 `diameter/radius/width/height` 是**校验**
  约束（与几何不一致即报错），其余约束类型只做声明，不驱动 Sketcher 求解器。
- `through_all` 的 pocket 固定 `Midplane=True` 以保证方向无关；盲孔方向由 `reverse` 控制，未做自动判定。
- fillet/chamfer 只接受 `all_vertical_edges` / `all_vertical_edges_of_hole`；选择器命中 0 条边时返回
  `OPERATION_FAILED`（含 `available_selectors`），不再静默跳过。
- 单一 `PartDesign::Body` 每文档每次调用；不支持多 Body、零件复用或复用已有壳体。
- 文档处于"无活动文档"时 `model_create` 会新建文档（名称取 `spec.name`）。
- `scripts/acceptance_phase1.py` 已由主 Agent 改为 Phase 1 工具子集断言，Phase 1/2 工具可共存；
  `tests/test_read_only_tools.py` 按 7 个工具更新。
- Phase 2 实现由子 Agent 完成；主 Agent 复核 `pytest` 72 passed、Phase 2 acceptance、Phase 1 acceptance
  子集修复，并把 fillet/chamfer 0 边从 warning 改为 `OPERATION_FAILED`。

## 6. Phase 3 前置条件

- `model_create` 目前每次新建 Body；Phase 3 的 assembly 需要"引用既有零件"的能力（按 Name 复用 Body）。
- 选择器语法已可扩展（`selectors.py` 的 `parse_selector`），Phase 3 可加 `part:<name>`、`mate:<name>`。
- Assembly solver 深度探测、`Assembly::JointGroup` + `JointType` 已确认可用（见 Phase 1 报告 §5）。
- 建议为写操作补"单飞"测试（并发两个 `model_create`），Phase 1 报告已列为延期项。
