# Agent 任务书 · Implement Phase 2 FeatureSpec prismatic 

> 由 context-governance 生成（2026-11-28 21:43）；派发前先跑 check_taskbook.py

## 目标
Implement Phase 2 FeatureSpec prismatic compiler and model_create/model_inspect/model_list per docs/ARCHITECTURE_PROMPT.md, docs/PROGRESS.md and docs/schemas/feature_spec.md. Read docs/qwen/PHASE2_DESIGN.md if present. Work in the repo; run unit tests and the FreeCAD acceptance; do not commit or push.

## 边界（禁止事项）
1. Only modify src/freecad_ai_mcp/, bridge/FreeCADMCPBridge/, docs/, tests/, scripts/acceptance_phase2.py; keep Phase 1 read-only contracts intact
2. No GUI automation, no raw Face/Edge selectors in public inputs, no script_execute, no assembly/drawing
3. Do not modify prototype/, .venv/, or git history; do not commit/push
4. 不得删测试、放宽断言或改门禁来「变绿」
5. 不得把原始大输出（> 8 KB）直接贴回上下文；先折叠再引用路径

## 返回格式
JSON: {summary, changed_files, tests, acceptance, risks, next}

## 预算
| 项 | 上限 |
|---|---|
| 工具调用 | 40 次 |
| 迭代 | 12 轮 |
| token | 120,000 |
| 墙钟 | 30 分钟 |

超预算时的动作：**降级为裁剪子集**（先摘要 + 只读必要文件），不得全量加载。

## 上下文策略
最小任务书（不继承父对话历史）

## 派生规则
不派生子 Agent（如需 fork，必须回到本 skill 重新出任务书）

## 交接要求
结论 + 证据指针（path:line 或 command output file）；不贴完整日志/diff

## 停止条件
达到「返回格式」中的验收标准即停；预算用尽即停；连续 2 轮没有新信息即停并报告阻塞点。
