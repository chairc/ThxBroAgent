# domain/subscription

订阅域：计划、计划权益、订阅与积分额度。计划只承载"能力与配额上限"，不承载权限码；
权限由 `domain/identity` 的 RBAC 承载，两者正交。

## 目录结构

```text
subscription/
├── __init__.py  # 包入口
├── models/  # 计划、权益、订阅与积分额度领域模型
├── repositories/  # 计划/订阅/积分额度仓储端口
└── services/  # 有效权益解析、额度链解析与积分定价纯函数
```

## 子包

| 子包 | 职责 |
| --- | --- |
| [`models/`](./models/README.md) | `Plan` / `PlanEntitlement` / `Subscription` / `CreditGrant` / `CreditLedgerEntry` / `TurnUsageRecord` / `TurnUsageSummary` 与状态枚举 |
| [`repositories/`](./repositories/README.md) | 计划读写、生效订阅查询与"同主体仅一条 active"写入端口；积分额度授予/流水与每轮 token 明细仓储端口 |
| [`services/`](./services/README.md) | 有效权益解析（组织 → 用户 → 默认计划）、超管/平台管理员套餐豁免规则、额度链解析（组织 → 个人 → 积分，覆盖 12 条消耗规则）、token-积分换算与定价（模型/功能倍率、缓存权重） |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 计划值仅作为配额默认来源；显式配额（如 `drive_user_quotas`）优先。
- 额度链与权益解析是两套语义：前者为可消耗资源（多段并存），后者为能力上限（命中即整包采用）。

## 验证

```bash
cd api
python -m pytest tests/app/domain/subscription -q
```

## 相关

- 上级包：[domain/README.md](../README.md)
