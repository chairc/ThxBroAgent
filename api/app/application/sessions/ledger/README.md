# sessions/ledger

任务台账

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `TaskLedgerService`；函数：`build_worker_view`、`build_ledger` | 任务账本应用服务(对标 TRAE 宝的"进度与成果统一汇总")；`build_ledger` 内部按条目投影/进行中排序/最近窗口/产物聚合/计数拆分为 `_ledger_item`、`_collect_running_items`、`_collect_recent_items`、`_build_artifact`、`_collect_artifacts`、`_build_counts` 纯函数 |

## 依赖

- 跨业务域：无
- 领域层：是
- 基础设施：无
- 核心配置：无

## 使用方

`app/bootstrap/wiring/sessions.py`、`app/interfaces/http/sessions/task_routes.py`

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。

`service.py` 投影和统计与仓储使用同一组状态。
