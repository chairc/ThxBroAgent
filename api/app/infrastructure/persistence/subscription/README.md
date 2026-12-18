# infrastructure/persistence/subscription

订阅域持久化：计划、计划权益、订阅与积分额度的表映射与仓储实现。

## 目录结构

```text
subscription/
├── __init__.py  # 包入口
├── models/  # plans / plan_entitlements / subscriptions / credit_grants / credit_ledger / llm_turn_usage ORM 模型
└── repositories/  # 计划、订阅与积分额度 PostgreSQL 实现
```

## 子包

| 子包 | 职责 |
| --- | --- |
| [`models/`](./models/README.md) | 六张表的 ORM 映射与领域转换 |
| [`repositories/`](./repositories/README.md) | 计划读写、订阅读写（同主体仅一条 active）、积分额度授予/流水（原子条件扣减防超发）与每轮 token 明细 |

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
