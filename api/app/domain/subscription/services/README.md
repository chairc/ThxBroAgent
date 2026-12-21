# domain/subscription/services

订阅域领域服务：只放与框架、数据库无关的纯函数。

## 目录结构

```text
services/
├── __init__.py  # 包入口
├── entitlement_resolver.py  # 有效权益解析
├── plan_exemption.py  # 套餐豁免规则（超管/平台管理员）
├── credit_chain.py  # 额度链解析与 token-积分换算
└── credit_pricing.py  # 积分定价配置与成本计算
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `entitlement_resolver.py` | `resolve_effective_plan`：组织订阅 → 用户订阅 → 默认计划，返回 (计划 key, 来源, 权益键值表) |
| `plan_exemption.py` | `PLAN_EXEMPT_ROLES`、`is_plan_exempt_role`、`is_plan_exempt_user`：超级管理员与平台管理员不受任何套餐计划约束的统一判定 |
| `credit_chain.py` | `resolve_credit_chain`（组织→个人→积分，覆盖 12 条消耗规则）、`compute_credits`（向上取整到两位小数）、`is_grant_active` / `is_grant_expired` / `sort_grants_for_consumption` |
| `credit_pricing.py` | `DEFAULT_CREDIT_PRICING`、`normalize_pricing`、`resolve_cached_token_weight`（模型级权重优先，缺省/非法值回退全局）、`compute_credit_cost`（模型/功能倍率与缓存权重，支持模型级权重覆盖，结果保留两位小数）、`validate_pricing` |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 只返回权益，不返回权限码。

## 验证

```bash
cd api
python -m pytest tests/app/domain/subscription -q
```

## 相关

- 上层包：[domain/subscription/README.md](../README.md)
