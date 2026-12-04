# infrastructure/persistence/identity/repositories

用户与第三方绑定仓储实现（实现 domain 端口）。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
├── db_identity_provider_repository.py  # 第三方平台配置PostgreSQL实现（secret 加解密）
├── db_user_contact_repository.py  # 已验证联系方式PostgreSQL实现
├── db_user_identity_repository.py  # 用户第三方绑定PostgreSQL实现
└── db_user_repository.py  # 用户仓库PostgreSQL实现
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `db_identity_provider_repository.py` | 平台配置读写，secret 加密落库、读取时解密 |
| `db_user_contact_repository.py` | 已验证联系方式保存、唯一值查询、用户列表和删除 |
| `db_user_identity_repository.py` | 绑定查询/写入/解绑，唯一约束冲突转 `ConflictError` |
| `db_user_repository.py` | 用户仓库PostgreSQL实现；用户名/手机号/邮箱查询与唯一约束冲突转换 |

## 依赖与边界

- 实现 `domain/<业务域>/repositories/` 的仓储协议；SQL 与事务在本层收口。
- 不得 import `interfaces` / `application` / `bootstrap`；跨域查询经 UoW 或仓储组合。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../../README.md)
- 上层包：[infrastructure/persistence/identity/README.md](../README.md)
