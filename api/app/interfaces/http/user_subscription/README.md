# 用户端套餐积分接口（`interfaces/http/user_subscription/`）

## 职责

面向当前登录用户的套餐积分自助接口，登录即可访问，所有查询均强制只返回
本人数据（`owner_type='user'`，`user_id` 来自 `get_current_user_id`）。
整体受 `CREDITS_USER_SUBSCRIPTION_ENABLED` 开关守卫（关闭时 404）。

## 目录内容

| 文件 | 职责 |
|---|---|
| `__init__.py` | 包说明 |
| `routes.py` | `/api/user-subscription/*` 路由：摘要、流水、每轮 token 用量、可升级计划、充值积分与升级套餐 |

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/user-subscription/summary` | 套餐状态、额度来源、剩余、有效期、可对话状态 |
| GET | `/api/user-subscription/ledger` | 本人积分流水分页 |
| GET | `/api/user-subscription/usage` | 本人每轮 token 消耗与积分扣费明细及汇总 |
| GET | `/api/user-subscription/plans` | 可升级的公开计划（active 且 personal/both） |
| POST | `/api/user-subscription/recharge` | 充值积分（内部入账并写流水） |
| POST | `/api/user-subscription/upgrade` | 升级个人套餐（切换订阅并发放新周期额度） |

## 依赖边界

- 路由只做参数整理与响应包装，业务逻辑在 `application/admin/services/credit_service.py`；
- 依赖注入走 `bootstrap/wiring/subscription.get_credit_service`；
- 不访问数据库与外部客户端。

## 验证

```bash
cd api && ./.venv/bin/python -m pytest -q tests/app/interfaces/endpoints/test_user_subscription_routes.py
```
