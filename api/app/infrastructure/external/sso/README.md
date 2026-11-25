# infrastructure/external/sso

标准 OIDC 客户端。

## 目录结构

```text
sso/
├── __init__.py  # 包入口
└── oidc_client.py  # 标准 OIDC 客户端。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `oidc_client.py` | 标准 OIDC 客户端。 |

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
