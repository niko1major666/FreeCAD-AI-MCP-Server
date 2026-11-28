# Agent 任务书 · Phase 3 probe/plan: confirm FreeCAD 1.0 

> 由 context-governance 生成（2026-11-28 21:45）；派发前先跑 check_taskbook.py

## 目标
Phase 3 probe/plan: confirm FreeCAD 1.0 Assembly API for native JointGroup/JointType and placement fallback; produce docs/PHASE_3_PLAN.md with AssemblySpec/tool/bridge contract and acceptance plan. Do not implement full tools yet.

## 边界（禁止事项）
1. Only add scripts/dev/phase3_probe.py and docs/PHASE_3_PLAN.md; do not modify src/, bridge/, tests/, or existing docs
2. Headless FreeCADCmd only; no GUI automation; no raw Face/Edge in public contracts; no drawing
3. Do not read files > 400 lines in full; use targeted Select-String/line ranges; do not commit/push; no sub-agents
4. 不得删测试、放宽断言或改门禁来「变绿」
5. 不得把原始大输出（> 8 KB）直接贴回上下文；先折叠再引用路径

## 返回格式
JSON: {summary, api_findings, recommended_design, open_questions, evidence, next}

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
