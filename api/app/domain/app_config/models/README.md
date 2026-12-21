# domain/app_config/models

应用运行时配置领域模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
├── app_config.py  # 运行时配置领域模型，含登录与默认关闭的注册策略。
└── llm_model.py  # 模型目录领域模型（官方/个人模型、配额、健康状态），并提供 LLMConfig 转换。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `app_config.py` | 运行时配置领域模型，含登录开关、默认关闭的注册渠道、第三方联系方式策略与资料库默认配额。 |
| `llm_model.py` | 模型目录领域模型：`LLMModel`/`ModelScope`/`ModelProvider`/`ModelQuota`，`to_llm_config()` 为运行时唯一转换出口；`resolved_role` 标识 fast/planner/vision 角色记录；`params.credit_multiplier` 为积分消耗倍率（0=免费、非 0=收费，`credit_multiplier` / `is_free_model` 属性解析）；`params.cached_token_weight` 为模型级缓存 token 权重（0~1，缺省或非法值返回 None 沿用全局配置，`cached_token_weight` 属性解析）。 |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 跨层能力通过 `app/domain/ports` 的 Protocol 获取；实现由组合根注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/app_config/README.md](../README.md)
