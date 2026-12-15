# domain/identity/repositories

用户、授权审计、第三方绑定与到期清理仓储端口。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
├── access_control_repository.py  # 角色与权限仓储端口（RBAC）
├── account_cleanup_repository.py  # 到期账户原子领取与个人数据清理端口
├── authz_audit_repository.py  # 授权审计追加与分页查询端口
├── identity_provider_repository.py  # 第三方平台配置仓储端口
├── organization_repository.py  # 组织与成员身份仓储端口
├── user_contact_repository.py  # 已验证联系方式仓储端口
├── user_identity_repository.py  # 用户第三方绑定仓储端口
└── user_repository.py  # 用户仓储端口。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `access_control_repository.py` | 权限码目录、角色 CRUD、用户角色全量授予、有效权限码查询与角色持有者查询；与服务授权仓储 `domain/admin/repositories/permission_repository.py` 职责不同 |
| `account_cleanup_repository.py` | 到期账户租约领取、会话文件清点、按依赖顺序清理个人数据与释放租约 |
| `authz_audit_repository.py` | 授权审计事件 `add` 与按作用域/动作/操作者/目标/时间分页查询 `list_events`（只追加，无更新/删除） |
| `identity_provider_repository.py` | 第三方平台配置读写端口 |
| `organization_repository.py` | 组织分页检索、成员关系增删、成员数批量统计与按 ID 删除端口（删除组织时成员/组织角色/授权由数据库级联清理） |
| `user_contact_repository.py` | 已验证联系方式的保存、所有者查询、按渠道删除与整体删除端口 |
| `user_identity_repository.py` | 第三方绑定命中、列表、计数与解绑端口 |
| `user_repository.py` | 用户仓储端口，含用户名/手机号/邮箱冲突检查、角色查询、待注销查询、分页用户查询（支持角色、关键词模糊与用户名/手机号精确过滤）与授权快照版本递增。 |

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

`account_cleanup_repository.py` 定义 DeletedSessionAssets 和到期清理端口。候选编号需经仓储复核。
