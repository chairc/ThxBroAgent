# interfaces/http/automation

自动化路由：定时/模板任务、执行历史、Webhook 与例程。

## 目录结构

```text
automation/
├── __init__.py  # 包入口
├── execution_item.py  # 执行记录领域模型到接口 Schema 的统一转换
├── routine_routes.py  # Q5例程路由 - 从会话蒸馏创建/列表/详情/更新/启停/删除
├── scheduled_task_routes.py  # 定时任务路由 - CRUD/启停/手动触发/执行历史
├── task_execution_routes.py  # 任务执行历史路由 - 全局执行历史/执行详情
├── template_task_routes.py  # 模板任务路由 - CRUD/触发执行(支持override)/执行历史
└── webhook_routes.py  # 自动化webhook路由 - Q4事件触发入口(AuthMiddleware白名单放行, HMAC签名鉴权)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `execution_item.py` | 执行记录领域模型到接口 Schema 的统一转换（时间补 UTC 标识） |
| `routine_routes.py` | Q5例程路由 - 从会话蒸馏创建/列表/详情/更新/启停/删除 |
| `scheduled_task_routes.py` | 定时任务路由 - CRUD/启停/手动触发/执行历史 |
| `task_execution_routes.py` | 任务执行历史路由 - 全局执行历史/执行详情 |
| `template_task_routes.py` | 模板任务路由 - CRUD/触发执行(支持override)/执行历史 |
| `webhook_routes.py` | 自动化webhook路由 - Q4事件触发入口(AuthMiddleware白名单放行, HMAC签名鉴权) |

## 依赖与边界

- 只做协议转换：参数校验 → 调用 `application` 服务 → 统一响应；不写业务规则。
- 不得直接访问数据库或基础设施客户端；跨层能力经应用服务注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[interfaces/http/README.md](../README.md)

`task_execution_routes.py` 保留精确触发类型并支持 automatic。

`scheduled_task_routes.py` 通过 exclude_unset 区分省略和清空。

`task_execution_routes.py` 历史支持筛选等待结果。
