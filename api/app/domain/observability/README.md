# 可观测性领域包（`app/domain/observability`）

会话级指标采集与持久化、MCP 轮询统计与 Shell 调用画像。位于 `api/app/domain/` 下；指标持久化经 `app.domain.ports.runtime.providers.get_redis` 获取 Redis 客户端，具体实现由组合根注册在基础设施层。

## 目录结构

```
observability/
├── metrics/       # 指标：会话级采集与持久化
└── profiling/     # 画像：轮询统计与 Shell 调用画像
```

## 模块职责

### metrics

| 模块 | 职责 |
| --- | --- |
| `collector.py` | `MetricsCollector`：会话级指标收集（计时、计数、快照） |
| `persister.py` | `MetricsPersister`：指标 Redis 持久化 |

### profiling

| 模块 | 职责 |
| --- | --- |
| `poll_stats.py` | `PollStatsCollector`：MCP 工具轮询统计 |
| `shell_call_profiler.py` | `ShellCallProfiler`：`shell_execute` 调用画像；`detect_loop_pattern` 识别重复命令 |

## 公共导出

包根保留唯一公共导出，供既有调用方使用：

```python
from app.domain.observability import MetricsCollector
```

其余类型统一从具体模块导入：

```python
from app.domain.observability.metrics.persister import MetricsPersister
from app.domain.observability.profiling.poll_stats import PollStatsCollector
from app.domain.observability.profiling.shell_call_profiler import ShellCallProfiler
```

## 关键链路

```
会话执行
  → metrics/collector.MetricsCollector（收集指标）
  → metrics/persister.MetricsPersister（写入 Redis）
  → 指标快照输出与持久化

排障与画像
  → profiling/poll_stats.PollStatsCollector（MCP 轮询）
  → profiling/shell_call_profiler.ShellCallProfiler（Shell 调用）
```

## 命名与分层约定

- 包目录使用小写职能名：`metrics`、`profiling`。
- 模块统一 `snake_case`，取消目录内冗余的 `metrics_` 前缀，仅保留 `__init__.py`。
- 全部使用绝对导入（`app.domain.observability.<子包>.<模块>`）。
- 指标与画像组件保持无状态或进程内轻状态；持久化通过端口/基础设施实现。

## 新增模块放置指引

| 需求 | 放置位置 |
| --- | --- |
| 新增会话指标采集 | `metrics/collector.py` |
| 新增指标持久化 | `metrics/persister.py` |
| 新增轮询统计 | `profiling/poll_stats.py` |
| 新增调用画像或模式识别 | `profiling/shell_call_profiler.py` |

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

import app.domain.observability as pkg

for module in pkgutil.walk_packages(pkg.__path__, pkg.__name__ + "."):
    importlib.import_module(module.name)
print("observability import ok")
PY
```
