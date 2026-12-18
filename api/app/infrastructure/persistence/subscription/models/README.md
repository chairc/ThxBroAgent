# infrastructure/persistence/subscription/models

订阅计划、计划权益与订阅 ORM 模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
└── plan.py  # plans / plan_entitlements / subscriptions 表映射
└── credit.py  # credit_grants / credit_ledger 表映射
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `plan.py` | `PlanModel`（`uuid` 主键，含 `scope` 类别）/ `PlanEntitlementModel`（`plan_uuid` 外键）/ `SubscriptionModel`（`plan_uuid` 外键）与领域转换；含"默认计划唯一""同主体仅一条 active"部分唯一索引 |
| `credit.py` | `CreditGrantModel` / `CreditLedgerModel` / `LLMTurnUsageModel` 与领域转换；含周期授予唯一、来源幂等唯一、主体索引与每轮 token 明细（用户/组织/会话）索引 |

## 依赖与边界

- 只做表映射与转换，不承载业务规则。
- 不得 import `interfaces` / `application` / `bootstrap`。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上层包：[infrastructure/persistence/subscription/README.md](../README.md)
