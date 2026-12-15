# infrastructure/persistence/identity/repositories

用户、组织、角色权限、授权审计、第三方绑定与到期清理仓储实现（实现 domain 端口）。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
├── db_access_control_repository.py  # 角色与权限PostgreSQL实现（RBAC）
├── db_account_cleanup_repository.py  # 到期账户租约与个人数据清理PostgreSQL实现
├── db_authz_audit_repository.py  # 授权审计PostgreSQL实现
├── db_identity_provider_repository.py  # 第三方平台配置PostgreSQL实现（secret 加解密）
├── db_organization_repository.py  # 组织与成员PostgreSQL实现
├── db_user_contact_repository.py  # 已验证联系方式PostgreSQL实现
├── db_user_identity_repository.py  # 用户第三方绑定PostgreSQL实现
└── db_user_repository.py  # 用户仓库PostgreSQL实现
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `db_access_control_repository.py` | 权限码目录、组织角色与平台角色（`scope=platform`）读取、角色读写（权限码全量覆盖）、用户角色全量授予、有效权限码查询、授予次数统计与角色持有者查询 |
| `db_account_cleanup_repository.py` | `FOR UPDATE SKIP LOCKED` 领取到期账户、会话文件与文件库对象清点、按依赖顺序删除个人行（含文件库节点/正文/共享/外链/收藏/用量/配额）并释放租约 |
| `db_authz_audit_repository.py` | 授权审计追加（flush）与条件分页查询：按作用域/组织/动作/操作者/目标用户/时间过滤，返回事件列表与总数 |
| `db_identity_provider_repository.py` | 平台配置读写，secret 加密落库、读取时解密 |
| `db_organization_repository.py` | 组织分页检索、成员关系增删、成员数按组织/按用户批量统计、按 ID 删除组织（成员/组织角色/授权由数据库级联清理） |
| `db_user_contact_repository.py` | 已验证联系方式保存、唯一值查询、用户列表、按渠道删除与整体删除 |
| `db_user_identity_repository.py` | 绑定查询/写入/解绑，唯一约束冲突转 `ConflictError` |
| `db_user_repository.py` | 用户仓库PostgreSQL实现；用户名/手机号/邮箱查询、角色与待注销查询、分页用户查询（关键词模糊与用户名/手机号精确过滤）、唯一约束冲突转换与授权快照版本批量递增 |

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

`db_account_cleanup_repository.py` 核实文件真实对象键和外部引用，失败后按租期冷却。

`db_account_cleanup_repository.py` 清理候选同时排除独立事件行和旧快照里的消息附件与文件事件。
