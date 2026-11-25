# domain/identity

身份领域包：用户/OIDC 模型、回调上下文纯函数与用户仓储协议。

## 目录结构

```text
identity/
├── __init__.py  # 包入口
├── oidc_context.py  # OIDC 协议无关的纯函数：PKCE 生成与回调上下文解析。
├── models/  # 用户与 OIDC 令牌领域模型。
└── repositories/  # 用户仓储端口。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `oidc_context.py` | OIDC 协议无关的纯函数：PKCE 生成与回调上下文解析。 |

## 子包

| 子包 | 职责 |
| --- | --- |
| [`models/`](./models/README.md) | 用户与 OIDC 令牌领域模型。 |
| [`repositories/`](./repositories/README.md) | 用户仓储端口。 |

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
