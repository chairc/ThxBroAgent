# domain/sessions/repositories

会话与排队消息仓储协议。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
├── session_queue_repository.py  # 会话排队消息仓储协议
└── session_repository.py  # 会话仓储端口。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `session_queue_repository.py` | 会话排队消息仓储协议 |
| `session_repository.py` | 会话仓储端口。 |

## 依赖与边界

- 只定义仓储端口（Protocol）；实现位于 `infrastructure/persistence/<业务域>/repositories/`。
- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/sessions/README.md](../README.md)

`session_repository.py` 历史条数独立于活跃条数。

`session_repository.py` 的 `get_branch_session_ids` 定义分支家族会话查询端口（分叉与 Worker 派生边无向连通）；`search_events` 支持 `exclude_session_ids` 批量隔离分支家族。
