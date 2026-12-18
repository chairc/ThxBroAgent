# interfaces/http

HTTP 路由根：21 个业务域路由，由 router.py 聚合到 /api。

## 目录结构

```text
http/
├── __init__.py  # 包入口
├── dependencies.py  # HTTP 请求级依赖：当前登录用户与功能开关守卫。
├── router.py  # HTTP 路由聚合（按业务域注册），挂载全局 RBAC 校验依赖。
├── authz/  # 接口 RBAC：路由策略表、灰度执行依赖与超管直通。
├── a2a/  # A2A 入站协议路由。
├── admin/  # 管理端路由：用户/组织/权限/内容治理/系统设置/应用配置/SMTP 邮件/技能。
├── app_config/  # 用户端模型配置路由：聊天可用模型与我的模型。
├── automation/  # 自动化路由：定时/模板任务、执行历史、Webhook 与例程。
├── bots/  # Bot 注册表与运行时路由。
├── connectors/  # 桌面连接器 WSS 接入路由。
├── desktop_release/  # 桌面端版本查询与发布管理路由。
├── drive/  # 文件库路由：文件夹/文件树与云空间用量。
├── files/  # 文件上传、元信息与下载路由。
├── identity/  # 认证路由：SSO 配置/回调、刷新、登出、当前用户。
├── knowledge/  # 知识库路由：库 CRUD、文档导入与检索预览。
├── memory/  # 用户长期记忆路由。
├── organization/  # 组织控制台路由：独立的 `/api/organization/**` 契约与组织作用域策略。
├── projects/  # 项目路由：项目 CRUD 与会话归属调整。
├── sandbox/  # 沙箱内部异步回调路由。
├── sessions/  # 会话路由：CRUD/聊天 SSE/文件/Shell/VNC/排队/任务账本。
├── skills/  # 技能中心路由：列表/详情/版本/安装/收藏/上传/提炼。
├── status/  # 状态查询与存活探针路由。
├── user_services/  # 用户自建 MCP/A2A 服务配置路由。
├── user_subscription/  # 用户端套餐积分路由：摘要/流水/每轮用量/可升级计划/充值/升级。
└── user_settings/  # 用户设置路由：助理回复语气与人设。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `dependencies.py` | HTTP 请求级依赖：当前登录用户、请求语言与功能开关守卫（订阅计划、用户套餐积分、额度管理、充值/升级等）；管理端授权统一由 `authz/` 路由策略执行。 |
| `router.py` | HTTP 路由聚合（按业务域注册）；`APIRouter` 级挂载 `enforce_route_permission`。 |

## 子包

| 子包 | 职责 |
| --- | --- |
| [`authz/`](./authz/README.md) | 接口 RBAC 鉴权：策略表、灰度模式、组织作用域与有效权限码校验。 |
| [`a2a/`](./a2a/README.md) | A2A 入站协议路由。 |
| [`admin/`](./admin/README.md) | 管理端路由：用户/组织/权限/内容治理/系统设置/应用配置/SMTP 邮件/技能/资料库配额/授权审计。 |
| [`app_config/`](./app_config/README.md) | 用户端模型配置路由：聊天可用模型与我的模型。 |
| [`automation/`](./automation/README.md) | 自动化路由：定时/模板任务、执行历史、Webhook 与例程。 |
| [`bots/`](./bots/README.md) | Bot 注册表与运行时路由。 |
| [`connectors/`](./connectors/README.md) | 桌面连接器 WSS 接入路由。 |
| [`desktop_release/`](./desktop_release/README.md) | 桌面端版本查询与发布管理路由。 |
| [`drive/`](./drive/README.md) | 文件库路由：文件夹/文件树与云空间用量。 |
| [`files/`](./files/README.md) | 文件上传、元信息与下载路由。 |
| [`identity/`](./identity/README.md) | 认证路由：SSO 配置/回调、刷新、登出、当前用户。 |
| [`knowledge/`](./knowledge/README.md) | 知识库路由：库 CRUD、文档导入与检索预览。 |
| [`memory/`](./memory/README.md) | 用户长期记忆路由。 |
| [`organization/`](./organization/README.md) | 组织控制台路由：独立的 `/api/organization/**` 契约与组织作用域策略。 |
| [`projects/`](./projects/README.md) | 项目路由：项目 CRUD 与会话归属调整。 |
| [`sandbox/`](./sandbox/README.md) | 沙箱内部异步回调路由。 |
| [`sessions/`](./sessions/README.md) | 会话路由：CRUD/聊天 SSE/文件/Shell/VNC/排队/任务账本。 |
| [`skills/`](./skills/README.md) | 技能中心路由：列表/详情/版本/安装/收藏/上传/提炼。 |
| [`status/`](./status/README.md) | 状态查询与存活探针路由。 |
| [`user_services/`](./user_services/README.md) | 用户自建 MCP/A2A 服务配置路由。 |
| [`user_subscription/`](./user_subscription/README.md) | 用户端套餐积分路由：摘要/流水/每轮 token 用量/可升级计划/充值积分/升级套餐（`CREDITS_USER_SUBSCRIPTION_ENABLED` 开关守卫，充值升级受 `CREDITS_RECHARGE_ENABLED` 守卫）。 |
| [`user_settings/`](./user_settings/README.md) | 用户设置路由：助理回复语气与人设。 |

## 依赖与边界

- 只做协议转换：参数校验 → 调用 `application` 服务 → 统一响应；不写业务规则。
- 跨层能力优先经应用服务注入；`dependencies.py` 与 `authz/` 仅通过 UoW 读取身份/授予数据，不直接拼 SQL。
- `authz/` 是管理端唯一授权闸门：命中策略即按权限码与作用域判定，管理前缀下未登记路由在 `AUTHZ_ADMIN_ROUTE_DEFAULT_DENY=on` 时默认拒绝；旧身份守卫已移除，详见该目录 README。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../README.md)
- 上层包：[interfaces/README.md](../README.md)
