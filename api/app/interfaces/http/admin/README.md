# interfaces/http/admin

管理端路由：用户/权限/内容治理/系统设置/应用配置/技能。

## 目录结构

```text
admin/
├── __init__.py  # 包入口
├── admin_content_routes.py  # 管理端内容治理路由(M3): 用户记忆/技能跨用户总览与处置
├── admin_deletion_routes.py  # 待注销账户列表与恢复期撤销(超管)
├── admin_routes.py  # 系统管理路由 - 用户管理（含超管手动创建）/MCP&A2A配置管理/权限分配
├── admin_skill_routes.py  # 管理端系统技能路由(C4技能自服务): 列表/启停/在线编辑/效果回流统计
├── app_config_routes.py  # 应用配置管理路由（含登录注册策略、MCP/A2A 与模型目录）
├── email_config_routes.py  # SMTP 配置与超管已验证邮箱测试邮件
├── identity_provider_routes.py  # 第三方登录平台配置(超管)
└── system_settings_routes.py  # 系统设置路由
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `admin_content_routes.py` | 管理端内容治理路由(M3): 用户记忆/技能跨用户总览与处置 |
| `admin_deletion_routes.py` | 待注销账户脱敏列表与恢复期撤销；审计不记录目标联系方式。 |
| `admin_routes.py` | 系统管理路由 - 用户管理与超管创建用户/MCP&A2A配置管理/权限分配 |
| `admin_skill_routes.py` | 管理端系统技能路由(C4技能自服务): 列表/启停/在线编辑/效果回流统计 |
| `app_config_routes.py` | 应用配置管理路由，校验注册渠道通知能力已就绪后才允许启用；`/models*` 为模型目录 CRUD/用量/审计，`/models/classification` 读写问题分类模型（fast 角色），`POST /models/{id}/probe` 立即巡检并回写健康状态。 |
| `email_config_routes.py` | SMTP 配置读写与超管专用测试邮件路由，密钥不回显。 |
| `identity_provider_routes.py` | 第三方登录平台 CRUD/启停/删除保护/连通性测试（超管） |
| `system_settings_routes.py` | 系统设置路由 |

## 依赖与边界

- 只做协议转换：参数校验 → 调用 `application` 服务 → 统一响应；不写业务规则。
- 不得直接访问数据库或基础设施客户端；跨层能力经应用服务注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[interfaces/http/README.md](../README.md)
