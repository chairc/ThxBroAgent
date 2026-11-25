# infrastructure/security

用户自建凭证落库加密。

## 目录结构

```text
security/
├── __init__.py  # 包入口
└── credential_cipher.py  # 用户自建 MCP/A2A 凭证的落库加密(D6)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `credential_cipher.py` | 用户自建 MCP/A2A 凭证的落库加密(D6) |

## 依赖与边界

- 实现 `domain/ports` 或仓储端口；可依赖 `domain` / `core`。
- 不得 import `interfaces` / `application` / `bootstrap`；超时、重试与降级在本层收口。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../README.md)
- 上层包：[infrastructure/README.md](../README.md)
