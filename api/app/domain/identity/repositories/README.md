# domain/identity/repositories

用户与第三方绑定仓储端口。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
├── identity_provider_repository.py  # 第三方平台配置仓储端口
├── user_contact_repository.py  # 已验证联系方式仓储端口
├── user_identity_repository.py  # 用户第三方绑定仓储端口
└── user_repository.py  # 用户仓储端口。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `identity_provider_repository.py` | 第三方平台配置读写端口 |
| `user_contact_repository.py` | 已验证联系方式的保存、所有者查询与删除端口 |
| `user_identity_repository.py` | 第三方绑定命中、列表、计数与解绑端口 |
| `user_repository.py` | 用户仓储端口，含用户名/手机号/邮箱冲突检查。 |

## 依赖与边界

- 只定义仓储端口（Protocol）；实现位于 `infrastructure/persistence/<业务域>/repositories/`。
- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/identity/README.md](../README.md)
