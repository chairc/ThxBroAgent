# infrastructure/persistence/identity/models

用户与第三方登录 ORM 模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
├── identity_provider.py  # 第三方平台配置ORM模型
├── user_identity.py  # 用户第三方绑定ORM模型
├── user_contact.py  # 已验证联系方式ORM模型
└── user.py  # 用户ORM模型
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `identity_provider.py` | `identity_providers` 表映射，secret 密文列 |
| `user_identity.py` | `user_identities` 表映射与领域转换 |
| `user_contact.py` | `user_contacts` 表映射、唯一所有权约束与领域转换 |
| `user.py` | 用户ORM模型，含认证版本、注销生命周期、清理租约与 `assistant_style` JSONB 偏好列 |

## 依赖与边界

- ORM 模型与领域模型的映射层；不得承载业务规则。
- 不得 import `interfaces` / `application` / `bootstrap`；表结构变更必须配迁移。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../../README.md)
- 上层包：[infrastructure/persistence/identity/README.md](../README.md)
