# interfaces/http/identity

认证路由：SSO 配置/回调、刷新、登出、当前用户（含权限码与组织摘要）、组织切换、邮箱验证码注册、邮箱密码登录、注册方式查询、第三方登录与绑定、自助注销与恢复。

## 目录结构

```text
identity/
├── __init__.py  # 包入口
├── auth_routes.py  # 认证路由 - SSO回调/登出/刷新令牌/获取当前用户/登录与注册方式
├── account_deletion_routes.py  # 注销影响预览/确认码/受理/恢复期撤销
└── third_party_routes.py  # 第三方登录发起/回调/首次注册补验证/绑定列表/解绑
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `auth_routes.py` | 认证路由 - SSO配置/回调、刷新、登出、当前用户（含平台权限码与组织摘要）、邮箱验证码注册与邮箱密码登录、`/auth/organizations` 与 `/auth/active-organization` 组织切换；仅公开已配置可用的注册渠道。 |
| `third_party_routes.py` | `/auth/third-party/{code}/authorize`、`/callback`、`/registration/challenges`、`/{code}/complete-registration`、`/bindings`、`DELETE /bindings/{id}` |
| `account_deletion_routes.py` | `GET /auth/account-deletion/impact`、`POST /challenges`、`POST /auth/account-deletion`、`POST /recovery-challenges`、`POST /cancel`；恢复入口公开但必须先完成一次性再验证。 |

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
