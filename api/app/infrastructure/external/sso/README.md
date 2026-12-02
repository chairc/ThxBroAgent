# infrastructure/external/sso

标准 OIDC 客户端与第三方登录固定适配器。

## 目录结构

```text
sso/
├── __init__.py  # 包入口
├── oidc_client.py  # 标准 OIDC 客户端。
└── providers/  # GitHub / 微信等第三方登录固定适配器与注册表
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `oidc_client.py` | 标准 OIDC 客户端。 |

## 子包

| 子包 | 职责 |
| --- | --- |
| [`providers/`](./providers/README.md) | 第三方登录固定适配器（GitHub/微信）、公共请求约束与注册表 |

## 依赖与边界

- 实现 `domain/ports` 或仓储端口；可依赖 `domain` / `core`。
- 不得 import `interfaces` / `application` / `bootstrap`；超时、重试与降级在本层收口。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[infrastructure/external/README.md](../README.md)
