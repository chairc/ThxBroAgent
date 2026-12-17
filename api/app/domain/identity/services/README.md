# domain/identity/services

身份域领域服务：只放与框架、数据库无关的纯函数。

## 目录结构

```text
services/
├── __init__.py  # 包入口
└── access_resolver.py  # 有效权限解析（平台身份特权 ∪ 角色权限并集）
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `access_resolver.py` | `resolve_effective_permission_codes`：预览用，超级管理员取全量，其余取全部授予的并集；普通用户的 `admin.*` / `page.admin.*` 恒被剔除 |
| `access_resolver.py` | `resolve_scoped_permission_codes`：鉴权用，按 `platform` / `organization` 作用域过滤授予，平台作用域不并入组织角色；普通用户的平台管理面权限码同样被剔除；`resolve_platform_user_permission_codes` 读取平台内置 user 角色权限码——组织作用域的 `asset.*` 码只取目标组织授予且属于该上限的部分（平台角色/平台级授予 asset 码不直接并入），非 asset 码保持并集 |
| `access_resolver.py` | `resolve_manageable_org_ids`：解析用户以 owner/admin 身份加入的组织集合 |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 计划权益不参与权限计算（计划不是角色），权益解析在 `domain/subscription/services/`。
- 预览函数把全部授予合并；鉴权函数按作用域过滤，二者口径差异是有意设计，改动前先看上方规格。

## 验证

```bash
cd api
python -m pytest tests/app/domain/identity -q
```

## 相关

- 上级包：[domain/identity/README.md](../README.md)
