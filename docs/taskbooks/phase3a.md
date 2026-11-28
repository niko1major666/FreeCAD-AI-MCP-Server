# Agent 任务书 · Phase 3A: implement AssemblySpec JSON/Ma

> 由 context-governance 生成（2026-11-28 21:55）；派发前先跑 check_taskbook.py

## 目标
Phase 3A: implement AssemblySpec JSON/Markdown schema and a pure-Python placement compiler/selector resolver with unit tests. Backend=placement only; native joints are deferred. Follow docs/PHASE_3_PLAN.md sections 4, 5, 6, 7.

## 边界（禁止事项）
1. Only modify docs/schemas/assembly_spec.{md,json}, src/freecad_ai_mcp/resources_data/assembly_spec.{md,json}, src/freecad_ai_mcp/compiler/assembly*.py, tests/test_assembly_*.py; do not modify bridge/, tools/, server.py or existing Phase 1/2 files
2. No FreeCAD import; no native joint creation; no GUI; no raw Face/Edge public inputs
3. Do not read files over 400 lines in full; no commit/push; no sub-agents
4. 不得删测试、放宽断言或改门禁来「变绿」
5. 不得把原始大输出（> 8 KB）直接贴回上下文；先折叠再引用路径

## 返回格式
JSON: {summary, changed_files, tests, risks, next}

## 预算
| 项 | 上限 |
|---|---|
| 工具调用 | 20 次 |
| 迭代 | 6 轮 |
| token | 60,000 |
| 墙钟 | 20 分钟 |

超预算时的动作：**降级为裁剪子集**（先摘要 + 只读必要文件），不得全量加载。

## 上下文策略
最小任务书（不继承父对话历史）

## 派生规则
不派生子 Agent（如需 fork，必须回到本 skill 重新出任务书）

## 交接要求
结论 + 证据指针；不贴完整日志/diff

## 停止条件
达到「返回格式」中的验收标准即停；预算用尽即停；连续 2 轮没有新信息即停并报告阻塞点。
