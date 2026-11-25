# domain/identity/models

用户与 OIDC 令牌领域模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
├── oidc.py  # OIDC 用户信息与令牌模型
└── user.py  # 用户领域模型
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `oidc.py` | OIDC 用户信息与令牌模型 |
| `user.py` | 用户领域模型 |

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
