# domain/subscription/models

订阅计划、计划权益与订阅领域模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
└── plan.py  # 计划、权益与订阅模型及状态枚举
└── credit.py  # 积分额度授予与流水模型及来源/方向枚举
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `plan.py` | `Plan`（含权益键值表，`scope` 类别）/ `PlanEntitlement` / `Subscription`；`SubscriptionSubjectType` / `SubscriptionStatus` / `EntitlementValueType` |
| `credit.py` | `CreditGrant` / `CreditLedgerEntry`；`CreditSourceType`（plan_cycle/recharge/admin_grant/signup_grant） / `CreditDirection` / `CreditGrantStatus`；积分字段为最多两位小数的 `float`，提供 `normalize_credit` / `ceil_credit`；`remaining` 计算保留两位小数；`TurnUsageRecord` / `TurnUsageSummary` / `TurnBillingDetail` 承载每轮 token 统计与分段扣费明细 |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上层包：[domain/subscription/README.md](../README.md)
