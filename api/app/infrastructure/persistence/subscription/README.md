# infrastructure/persistence/subscription

订阅域持久化：计划、计划权益与订阅的表映射与仓储实现。

## 目录结构

```text
subscription/
├── __init__.py  # 包入口
├── models/  # plans / plan_entitlements / subscriptions ORM 模型
└── repositories/  # 计划与订阅 PostgreSQL 实现
```

## 子包

| 子包 | 职责 |
| --- | --- |
| [`models/`](./models/README.md) | 三张表的 ORM 映射与领域转换 |
| [`repositories/`](./repositories/README.md) | 计划读写与订阅读写（同主体仅一条 active） |

## 依赖与边界

- 不得 import `interfaces` / `application` / `bootstrap`；表结构变更必须配迁移。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 领域包：[domain/subscription/README.md](../../../domain/subscription/README.md)
