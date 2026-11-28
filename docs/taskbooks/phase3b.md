# Agent 任务书 · Phase 3B: implement the placement-first 

> 由 context-governance 生成（2026-11-28 22:02）；派发前先跑 check_taskbook.py

## 目标
Phase 3B: implement the placement-first assembly bridge and MCP tools per docs/PHASE_3_PLAN.md sections 5-7 and docs/schemas/assembly_spec.json. Add bridge assembly.geometry/create/add_joint/solve/inspect/list, MCP tools assembly_create/add_joint/solve/inspect/list, geometry port inspection, fake-bridge tests and tool-count updates. Native joints remain deferred; no FreeCAD acceptance in 3B (3C).

## 边界（禁止事项）
1. Only modify bridge/FreeCADMCPBridge/assembly.py, operations.py, src/freecad_ai_mcp/tools/assembly_tools.py, tools/__init__.py, server.py if needed, tests/test_assembly_tools.py plus tool-count tests, scripts/acceptance_phase2.py subset assertion, docs/bridge-contract.md and its packaged copy, README tool table; do not change 3A compiler semantics
2. Placement backend only; no native JointGroup solver path; no GUI automation; no raw Face/Edge public inputs; no drawing/script_execute
3. Do not read files over 400 lines in full; no commit/push; no sub-agents
4. 不得删测试、放宽断言或改门禁来「变绿」
5. 不得把原始大输出（> 8 KB）直接贴回上下文；先折叠再引用路径

## 返回格式
JSON: {summary, changed_files, tests, risks, next}

## 预算
| 项 | 上限 |
|---|---|
| 工具调用 | 25 次 |
| 迭代 | 8 轮 |
| token | 80,000 |
| 墙钟 | 25 分钟 |

超预算时的动作：**降级为裁剪子集**（先摘要 + 只读必要文件），不得全量加载。

## 上下文策略
最小任务书（不继承父对话历史）

## 派生规则
不派生子 Agent（如需 fork，必须回到本 skill 重新出任务书）

## 交接要求
结论 + 证据指针；不贴完整日志/diff

## 停止条件
达到「返回格式」中的验收标准即停；预算用尽即停；连续 2 轮没有新信息即停并报告阻塞点。
