# domain/identity/models

用户与 OIDC 令牌、第三方账号领域模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
├── assistant_style.py  # 助理回复语气与人设模型
├── oidc.py  # OIDC 用户信息与令牌模型
├── third_party.py  # 第三方平台配置、外部资料与绑定模型
├── user_contact.py  # 已验证手机号/邮箱模型
└── user.py  # 用户领域模型
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `assistant_style.py` | `AssistantTone` / `AssistantPersonaPreset` / `AssistantStyle`，以及读侧归一化 `normalize_assistant_style`、`is_blank_style`、`sanitize_persona_text` |
| `oidc.py` | OIDC 用户信息与令牌模型 |
| `third_party.py` | `IdentityProvider` / `ExternalProfile` / `UserIdentity` / `OAuthTokenResult` / `ThirdPartyIntent` |
| `user_contact.py` | 已验证手机号/邮箱及其规范化值、地区和验证时间 |
| `user.py` | 用户领域模型及认证版本、注销生命周期、恢复状态与清理租约字段 |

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
- 上层包：[domain/identity/README.md](../README.md)
