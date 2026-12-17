# application/identity/access

登录后用户访问摘要：平台作用域权限码、已加入组织及组织作用域权限码、当前组织切换。

## 目录结构

```text
access/
├── __init__.py  # 导出 DTO 与服务
└── service.py   # UserAccessService
```

## 模块与入口

| 入口 | 职责 |
| --- | --- |
| `UserAccessService.get_access(user_id)` | 读取平台/组织权限码与组织角色摘要；超管取全量平台权限码 |
| `UserAccessService.list_organizations(user_id)` | 读取用户已加入组织摘要 |
| `UserAccessService.set_active_organization(user_id, org_id)` | 校验 active 成员关系并持久化 `users.active_org_id` |

## 依赖与边界

- 只依赖 UoW 端口与领域模型；权限计算复用 `domain/identity/services/access_resolver.py`。
- 平台作用域不并入组织内授予；组织作用域只并入目标组织的授予；组织作用域 `asset.*` 码还需属于平台内置 `user` 角色已勾选码（组织角色授予 ∩ 平台上限），无有效组织时前端回退平台级权限。
- 不产出计划权益（计划不是角色）。

## 验证

```bash
cd api
python -m pytest tests/app/application/identity/test_user_access_service.py -q
```
