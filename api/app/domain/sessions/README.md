# 会话领域包（`app/domain/sessions`）

会话、消息、计划、事件与排队消息的领域模型，以及会话运行期的事件消费、生命周期协作与只读投影。位于 `api/app/domain/` 下，向上被 `application` / `interfaces` 调用，仓储实现位于 `infrastructure/persistence/sessions/`。

## 目录结构

```
sessions/
├── context/         # 上下文：阶段状态块、溢出结果登记、任务工作笔记
├── projections/     # 只读投影：轨迹回放视图、会话来源派生
├── events/          # 事件协作：Flow 事件泵、工具事件展示
├── lifecycle/       # 生命周期：取消协调、会话生命周期守卫
├── models/          # 领域模型：事件、消息、计划、会话、排队消息
└── repositories/    # 仓储协议：会话、会话排队消息
```

## 模块职责

### context

| 模块 | 职责 |
| --- | --- |
| `state_block.py` | 阶段切换状态块：纯函数构建与识别，长度硬上限 8000 字符 |
| `store.py` | 会话级溢出结果句柄登记处，支持跨副本 Redis 写穿与进程内降级 |
| `task_notes.py` | 任务工作笔记：复用 `sessions.memories` JSONB，限制序列化体积 |

### projections

| 模块 | 职责 |
| --- | --- |
| `replay_view_builder.py` | 将 append-only 事件流聚合为"轮次 → 步骤 → 工具调用"的复盘视图 |
| `session_origin.py` | 由既有列派生会话来源（手动 / 子任务 / Bot / 自动化 / 分叉） |

### events

| 模块 | 职责 |
| --- | --- |
| `flow_event_pump.py` | Flow 事件泵：生产者/消费者合并、Shell 轮询、附件兜底、跨副本停止传播 |
| `tool_event_presenter.py` | 工具事件展示器：按工具类型补全前端可消费的 `ToolContent` |

### lifecycle

| 模块 | 职责 |
| --- | --- |
| `cancellation_coordinator.py` | 取消协调：停止感知、取消来源分类、终止事件写入与状态收敛 |
| `session_lifecycle_guard.py` | 生命周期守卫：启动心跳、进度发布、事件消费副作用、降级总结、终局收尾 |

### models

| 模块 | 职责 |
| --- | --- |
| `event.py` | SSE 事件契约：`BaseEvent` 及 `PlanEvent` / `MessageEvent` / `ToolEvent` / `ErrorEvent` / `WaitEvent` / `DoneEvent` / `FileEvent` 等 |
| `message.py` | 消息与附件模型 |
| `plan.py` | `Plan`、`Step`、`ExecutionStatus`、`StepType` |
| `session.py` | `Session`、`SessionStatus`、`FileReadResponse`、`ShellReadResponse`、`ConsoleRecord` |
| `session_queue.py` | 排队消息模型、状态机迁移校验、退避与预览工具 |

### repositories

| 模块 | 职责 |
| --- | --- |
| `session_repository.py` | 会话仓储端口（Protocol） |
| `session_queue_repository.py` | 会话排队消息仓储端口（Protocol） |

## 关键数据流

```
用户对话
  → application/agents/agent_service
  → domain/agents/runtime/agent_task_runner
      → events/flow_event_pump（消费 Flow 事件、Shell 轮询、附件兜底）
      → events/tool_event_presenter（补全 ToolContent）
      → models/event（事件契约）
  → interfaces SSE 映射 → 前端

上下文增强
  → domain/agents/orchestration/planner_react_flow
      → context/state_block（阶段切换时重建）
      → context/task_notes（计划目标 / 下一步 / 约束）
      → context/store（超长结果溢出句柄）
  → domain/agents/tools/result_recall（按句柄召回）

只读查询
  → interfaces/http/sessions/session_routes → projections/replay_view_builder
  → application/sessions/task_ledger_service → projections/session_origin
```

## 命名与分层约定

- 包目录使用小写职能名：`context`、`projections`、`events`、`lifecycle`、`models`、`repositories`。
- 模块统一 `snake_case`，取消私有 `_` 前缀，仅保留 `__init__.py`。
- 按角色使用稳定后缀：`*_repository`（仓储端口）、`*_coordinator` / `*_guard`（生命周期协作）、`*_pump` / `*_presenter`（事件处理）、`*_builder`（投影构建）、`*_store` / `*_block`（上下文组件）。
- 全部使用绝对导入（`app.domain.sessions.<子包>.<模块>`）。
- `models/event.py` 是 SSE 事件契约：新增字段必须可选且有默认值，禁止改字段语义或删字段。
- `repositories/` 仅定义 Protocol 端口，实现放在 `infrastructure/persistence/sessions/`，不得在领域层直连数据库。
- `context/`、`projections/` 内的函数以纯函数、无 IO 为默认设计；需要 IO 时通过端口注入。

## 新增模块放置指引

| 需求 | 放置位置 |
| --- | --- |
| 新增 SSE 事件类型或事件字段 | `models/event.py`（按契约约束评审） |
| 新增计划 / 步骤结构 | `models/plan.py` |
| 新增会话字段或读取响应 | `models/session.py` |
| 新增排队消息状态或退避策略 | `models/session_queue.py` |
| 新增持久化端口 | `repositories/` |
| 新增事件消费 / 展示逻辑 | `events/` |
| 新增取消、心跳、终局收尾逻辑 | `lifecycle/` |
| 新增上下文构建、状态块或笔记 | `context/` |
| 新增只读聚合视图或来源派生 | `projections/` |

## 验证

```bash
cd api
uv run python -m pytest -q
```

移动或重命名模块后，建议额外做一次全包导入冒烟：

```bash
cd api
uv run python - <<'PY'
import importlib
import pkgutil

import app.domain.sessions as pkg

for module in pkgutil.walk_packages(pkg.__path__, pkg.__name__ + "."):
    importlib.import_module(module.name)
print("sessions import ok")
PY
```
