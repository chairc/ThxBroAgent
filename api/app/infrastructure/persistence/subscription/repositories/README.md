# infrastructure/persistence/subscription/repositories

订阅仓储 PostgreSQL 实现（实现 `domain/subscription/repositories/` 端口）。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
└── db_subscription_repository.py  # 计划与订阅读写实现
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `db_subscription_repository.py` | `DBSubscriptionRepository`：计划列表/详情/默认计划、保存计划（权益全量覆盖）、生效订阅查询与批量查询、保存订阅（先把同主体旧 active 置 canceled）、按主体删除全部订阅 |

## 依赖与边界

- SQL 与事务在本层收口；不得 import `interfaces` / `application` / `bootstrap`。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上层包：[infrastructure/persistence/subscription/README.md](../README.md)
