# domain/agents/orchestration

Planner / ReAct Agent 与 PlannerReAct 主流程。

## 目录结构

```text
orchestration/
├── __init__.py  # 包入口
├── base_flow.py  # Flow 基类与状态定义。
├── plan_update_policy.py  # 条件化计划更新策略(Batch 30 / )
├── planner_agent.py  # 规划 Agent。
├── planner_react_flow.py  # Planner→ReAct→Summarize 流程。
└── react_agent.py  # ReAct 执行 Agent。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `base_flow.py` | Flow 基类与状态定义。 |
| `plan_update_policy.py` | 条件化计划更新策略(Batch 30 / ) |
| `planner_agent.py` | 规划 Agent。 |
| `planner_react_flow.py` | Planner→ReAct→Summarize 流程。 |
| `react_agent.py` | ReAct 执行 Agent。 |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 跨层能力通过 `app/domain/ports` 的 Protocol 获取；实现由组合根注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/agents/README.md](../README.md)
