# domain/identity

身份领域包：用户生命周期、已验证联系方式、组织与成员、角色与权限（RBAC）、授权审计、OIDC/第三方账号模型、回调上下文纯函数与仓储协议。

## 目录结构

```text
identity/
├── __init__.py  # 包入口
├── oidc_context.py  # OIDC 协议无关的纯函数：PKCE 生成与回调上下文解析。
├── models/  # 用户、组织、角色权限、授权审计、OIDC 令牌与第三方账号领域模型。
├── repositories/  # 用户、组织、角色权限、授权审计与第三方绑定仓储端口。
└── services/  # 有效权限解析等纯函数领域服务。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `oidc_context.py` | OIDC 协议无关的纯函数：PKCE 生成与回调上下文解析。 |

## 子包

| 子包 | 职责 |
| --- | --- |
| [`models/`](./models/README.md) | 用户生命周期、组织与成员、角色权限、授权审计、联系方式、OIDC 令牌与第三方账号领域模型。 |
| [`repositories/`](./repositories/README.md) | 用户、组织、角色权限、授权审计、联系方式、平台配置与第三方绑定仓储端口。 |
| [`services/`](./services/README.md) | 有效权限解析：平台身份特权与角色权限并集。 |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 跨层能力通过 `app/domain/ports` 的 Protocol 获取；实现由组合根注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../README.md)
- 上层包：[domain/README.md](../README.md)
