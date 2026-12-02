# 身份域端口（`app/domain/ports/identity`）

第三方账号登录所需的平台适配器契约。应用层只依赖本包 Protocol，
具体平台实现由 `infrastructure/external/sso/providers` 提供并由注册表解析。

## 目录结构

```text
identity/
├── __init__.py     # 包入口
└── third_party.py  # ThirdPartyAuthProvider
```

## 模块职责

| 模块 | 契约 | 消费方 |
| --- | --- | --- |
| `third_party.py` | `ThirdPartyAuthProvider` | `application/identity/third_party`、`infrastructure/external/sso/providers` |

## 约束

- 端口只定义契约，禁止 IO、读配置、建立连接或依赖 `application` / `infrastructure`。
- 只暴露 `IdentityProvider` / `ExternalProfile` 等领域模型，不得泄漏 HTTP、SQLAlchemy 或平台 SDK 类型。
