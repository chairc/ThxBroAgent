# Bot 领域包（`app/domain/bots`）

Bot 的领域实现：预算与工具策略、群聊角色路由与 @ 提及解析、委派实例运行注册，以及 legacy A2A 投影规则。位于 `api/app/domain/` 下，仓储实现位于 `infrastructure/persistence/bots/`。

## 目录结构

```
bots/
├── policy/        # 治理策略：预算、工具策略
├── routing/       # 路由：角色分配、@ 提及解析
├── runtime/       # 运行：委派实例运行注册表
├── compat/        # 兼容：legacy A2A → Bot 投影
├── models/        # 领域模型：Bot、Bot 运行时
└── repositories/  # 仓储协议：Bot
```

## 模块职责

### policy

| 模块 | 职责 |
| --- | --- |
| `budget.py` | `BotBudgetTracker`：token 与成本（单价换算）的执行期追踪与判定；`resolve_bot_budget_limits` 解析预算上限 |
| `tool_policy.py` | `PolicyBoundTool`、`bind_tool_policy`：按 Bot 工具策略约束可调用工具 |

### routing

| 模块 | 职责 |
| --- | --- |
| `role_router.py` | `BotRoleRouter`：把子任务按岗位分配给同一群体内的远端 Bot |
| `mention.py` | 群聊 @ 直呼解析：`extract_mentions`、`resolve_mention`、候选格式化 |

### runtime / compat

| 模块 | 职责 |
| --- | --- |
| `runtime/run_registry.py` | `BotRunRegistry`：委派实例的心跳、终态、深度反查与 stale 清理 |
| `compat/legacy_mapping.py` | legacy A2A → Bot 的纯函数投影规则（id / version / slug / name / 可见性 / 状态） |

### models / repositories

| 模块 | 职责 |
| --- | --- |
| `models/bot.py` | `BotDescriptor`、`BotVersionSnapshot`、状态/传输/可见性枚举 |
| `models/bot_runtime.py` | `BotRuntimeProfile`、`BotBudgetConfig`、`BotToolPolicy` |
| `repositories/bot_repository.py` | Bot 持久化端口 |

## 关键链路

```
群聊消息
  → routing/mention.extract_mentions（识别 @ 目标）
  → routing/role_router.BotRoleRouter（按岗位分配子任务）
  → agents/runtime/agent_task_runner 或 agents/tools/a2a（委派执行）
  → runtime/run_registry（实例心跳、终态与过期清理）

执行预算与工具约束
  → policy/budget.BotBudgetTracker（token / 成本）
  → policy/tool_policy.bind_tool_policy（工具白名单）
```

## 命名与分层约定

- 包目录使用小写职能名：`policy`、`routing`、`runtime`、`compat`、`models`、`repositories`。
- 模块统一 `snake_case`，取消目录内冗余的 `bot_` 前缀，仅保留 `__init__.py`。
- 全部使用绝对导入（`app.domain.bots.<子包>.<模块>`）。
- `repositories/` 只定义协议，实现放在 `infrastructure/persistence/bots/`。

## 新增模块放置指引

| 需求 | 放置位置 |
| --- | --- |
| 新增预算或成本控制逻辑 | `policy/budget.py` |
| 新增工具策略约束 | `policy/tool_policy.py` |
| 新增角色路由或 @ 解析规则 | `routing/` |
| 新增运行实例注册 / 心跳 / 清理 | `runtime/run_registry.py` |
| 新增 legacy 兼容投影 | `compat/legacy_mapping.py` |
| 新增 Bot 数据结构 | `models/` |
| 新增持久化端口 | `repositories/` |

## 验证

```bash
cd api
uv run python -m pytest -q
```

```bash
cd api
uv run python - <<'PY'
import importlib
import pkgutil

import app.domain.bots as pkg

for module in pkgutil.walk_packages(pkg.__path__, pkg.__name__ + "."):
    importlib.import_module(module.name)
print("bots import ok")
PY
```
