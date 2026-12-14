# domain/subscription

订阅域：计划、计划权益与订阅。计划只承载"能力与配额上限"，不承载权限码；
权限由 `domain/identity` 的 RBAC 承载，两者正交。

## 目录结构

```text
subscription/
├── __init__.py  # 包入口
├── models/  # 计划、权益与订阅领域模型
├── repositories/  # 计划与订阅仓储端口
└── services/  # 有效权益解析纯函数
```

## 子包

| 子包 | 职责 |
| --- | --- |
| [`models/`](./models/README.md) | `Plan` / `PlanEntitlement` / `Subscription` 与状态枚举 |
| [`repositories/`](./repositories/README.md) | 计划读写、生效订阅查询与"同主体仅一条 active"写入端口 |
| [`services/`](./services/README.md) | 有效权益解析：组织订阅 → 用户订阅 → 默认计划 |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 计划值仅作为配额默认来源；显式配额（如 `drive_user_quotas`）优先。

## 验证

```bash
cd api
python -m pytest tests/app/domain/subscription -q
```

## 相关

- 上级包：[domain/README.md](../README.md)
