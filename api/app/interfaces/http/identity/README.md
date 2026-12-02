# interfaces/http/identity

认证路由：SSO 配置/回调、刷新、登出、当前用户、第三方登录与绑定。

## 目录结构

```text
identity/
├── __init__.py  # 包入口
├── auth_routes.py  # 认证路由 - SSO回调/登出/刷新令牌/获取当前用户/登录方式
└── third_party_routes.py  # 第三方登录发起/回调/绑定列表/解绑
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `auth_routes.py` | 认证路由 - SSO回调/登出/刷新令牌/获取当前用户/登录方式（含可选 `third_party`） |
| `third_party_routes.py` | `/auth/third-party/{code}/authorize`、`/callback`、`/bindings`、`DELETE /bindings/{id}` |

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
