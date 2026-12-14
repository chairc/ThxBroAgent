# domain/subscription/models

订阅计划、计划权益与订阅领域模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
└── plan.py  # 计划、权益与订阅模型及状态枚举
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `plan.py` | `Plan`（含权益键值表）/ `PlanEntitlement` / `Subscription`；`SubscriptionSubjectType` / `SubscriptionStatus` / `EntitlementValueType` |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上层包：[domain/subscription/README.md](../README.md)
