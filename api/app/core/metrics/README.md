# Prometheus 指标包（`app/core/metrics`）

api 侧 Prometheus 指标定义与观测函数的集中存放位置。按指标域拆分定义模块，观测函数单独归类，包入口统一再导出，调用方继续使用 `app.core.metrics`。

## 多进程模型

- uvicorn 以多 worker 运行时，每个 worker 独立进程写指标，经 `PROMETHEUS_MULTIPROC_DIR` 共享目录聚合；`/metrics` 端点用 `MultiProcessCollector` 汇总。
- `Gauge` 的 `multiprocess_mode` 语义：`livesum` 用于跨 worker 求和（活跃连接数、任务数、沙箱数等全局总量），`max` 用于"任一正常即正常"的健康位。

## 目录结构

```
metrics/
├── __init__.py          # 统一再导出全部指标与观测函数
├── authz.py             # 授权权限快照缓存与解析来源
├── sse.py               # SSE 连接、PubSub 池、缓存请求
├── runtime.py           # 任务数、数据库连接池
├── sandbox.py           # 沙箱创建/活跃/休眠/预热池
├── llm.py               # LLM 信号量、限流、模型分级、上下文 token
├── mcp.py               # MCP 调用/耗时/连接池/健康/熔断
├── agent.py             # 会话锁、排队、A2A、工具、交付、计划、Worker、看门狗
├── automation.py        # 自动化 Webhook/MCP 事件、A2A 入站、Bot 预算
├── observers.py         # SSE/缓存/任务/会话锁/排队观测函数
├── observers_llm.py     # LLM 观测函数
├── observers_mcp.py     # MCP 观测函数
└── observers_agent.py   # 沙箱/交付/工具/Worker/A2A/Bot 预算与运行时 gauge 刷新
```

## 模块职责

### 指标定义

| 模块 | 主要指标 |
| --- | --- |
| `authz.py` | `authz_snapshot_cache_total{result=hit/miss/read_error/write_error}`、`authz_permission_resolve_total{source=cache/database}`、`authz_denials_total{mode,reason}` |
| `sse.py` | `sse_active_connections`、`pubsub_pool_*`、`cache_requests_total` |
| `runtime.py` | `tasks_active`、`db_pool_size`、`db_pool_checked_out` |
| `sandbox.py` | `sandbox_create_duration_seconds`、`sandbox_active`、`sandbox_hibernated`、`sandbox_pool_warm` |
| `llm.py` | `llm_semaphore_wait_seconds`、`llm_rate_limited_total`、`agent_llm_tier_resolved_total`、`agent_llm_context_tokens` |
| `mcp.py` | `mcp_invoke_*`、`mcp_pool_*`、`mcp_server_health`、`mcp_circuit_state` |
| `agent.py` | 会话锁、`agent_queue_*`、`agent_tool_*`、`agent_delivery_*`、`agent_plan_degraded`、`agent_reply_language`、`agent_worker_sessions`、`watchdog_*` |
| `automation.py` | `automation_webhook_requests_total`、`automation_mcp_*`、`a2a_inbound_*`、`bot_budget_*` |

### 观测函数

| 模块 | 职责 |
| --- | --- |
| `observers.py` | `sse_connected/disconnected`、缓存、任务、会话锁、排队 |
| `observers_llm.py` | 信号量等待、限流、上下文 token、`track_llm_semaphore` |
| `observers_mcp.py` | MCP 调用、连接池、健康、熔断 |
| `observers_agent.py` | 沙箱生命周期、交付、工具、Worker、A2A、Bot 预算，以及 `refresh_runtime_gauges` |

## 使用约定

- 统一从包入口导入，禁止直接依赖子模块路径：

```python
from app.core.metrics import observe_queue_depth, AGENT_QUEUE_DEPTH
# 或保留既有写法
from app.core import metrics
metrics.observe_queue_depth(depth)
```

- `refresh_runtime_gauges` 由 `/metrics` 抓取时调用，无后台常驻任务；未注入采集器时安全跳过。
- 标签必须是有界枚举（如 `op` / `tier` / `agent` / `tool`），禁止使用会话 ID、用户 ID 等高基数标签。

## 新增指标规范

1. 在对应域模块中定义指标对象，命名遵循 Prometheus 约定：`Counter` 以 `_total` 结尾，耗时用 `Histogram` 且单位为秒。
2. 观测函数放入对应的 `observers*.py`，函数名使用 `observe_*` / `track_*` 前缀。
3. 在 `metrics/__init__.py` 中同步再导出，保证 `from app.core.metrics import X` 可用。
4. 同一个指标名只允许定义一次，避免重复注册；跨模块引用通过包入口或定义模块导入。
5. 新增高成本标签前先评估基数，必要时用白名单兜底（参考 `_CONTEXT_TOKEN_AGENT_LABELS`）。

## 验证

```bash
cd api
uv run python -m pytest -q

# 导入与注册冒烟
uv run python - <<'PY'
from app.core import metrics

print("metrics import ok", metrics.AGENT_QUEUE_DEPTH._name)
PY
```
