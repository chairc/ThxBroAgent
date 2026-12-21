# 订阅领域测试

覆盖订阅域纯函数：有效权益解析（组织订阅优先于用户订阅，其次默认计划）与套餐豁免规则。

## 覆盖范围

| 文件 | 覆盖点 |
| --- | --- |
| `test_entitlement_resolver.py` | 组织优先 / 用户优先于默认 / 默认计划回落 / 无计划返回空权益 |
| `test_plan_exemption.py` | 超管与平台管理员豁免、普通用户/空值不豁免、用户对象按 role 判定 |
| `test_credit_chain.py` / `test_credit_conversion.py` / `test_credit_pricing.py` | 额度链、换算与定价纯函数 |
