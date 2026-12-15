# domain

领域层根：按业务域组织模型、规则、Agent/Flow/Tool、端口与仓储协议；依赖只能向内。

## 目录结构

```text
domain/
├── __init__.py  # 包入口
├── errors.py  # 通用领域异常：跨层共享的异常基类与通用失败类型
├── a2a/  # A2A 入站领域包：入站请求模型与仓储协议。
├── admin/  # 管理端领域包：权限与系统设置的仓储协议。
├── agents/  # Agent 规划、执行、工具装配与交付验收的领域实现。
├── app_config/  # 应用配置领域包：运行时配置模型与仓储协议。
├── automation/  # 自动化领域包：任务/例程模型、模板渲染与 Webhook 语义过滤。
├── bots/  # Bot 注册表、运行时、路由与预算策略的领域模型与端口。
├── desktop_release/  # 桌面端发布领域包：发布记录模型与仓储协议。
├── drive/  # 文件库领域包：树节点、正文、共享、外链、收藏、配额与权限规则。
├── experiments/  # 实验分组解析：预算策略 A/B 实验。
├── files/  # 文件领域包：模型、仓储端口、交付/媒体协调与展示服务。
├── identity/  # 身份领域包：用户/组织/角色权限（RBAC）/授权审计/OIDC 模型、回调上下文纯函数与仓储协议。
├── knowledge/  # 知识库领域包：模型、解析、检索策略与仓储协议。
├── memory/  # 用户长期记忆领域包：记忆模型、配置与仓储协议。
├── observability/  # 可观测性领域包：会话指标采集、持久化与调用画像。
├── ports/  # 跨层能力端口：以 Protocol 定义 LLM/沙箱/搜索/存储/任务等能力。
├── projects/  # 项目领域包：项目模型与仓储协议。
├── sessions/  # 会话领域包：模型、事件、生命周期、上下文、投影与仓储协议。
├── skills/  # 技能领域包：模型、解析校验、提示词缓存、领域服务与仓储协议。
├── status/  # 运行状态领域包：健康状态模型。
└── subscription/  # 订阅域：计划、计划权益与订阅模型、仓储协议与权益解析。
```

## 模块与入口

| 模块 | 说明 |
| --- | --- |
| `errors.py` | `DomainError` 基类与 `NotFoundError` / `ValidationError` / `ServerRequestsError`，供领域、基础设施与应用层共同引用 |

其余职责由下方子包承担。

## 子包

| 子包 | 职责 |
| --- | --- |
| [`a2a/`](./a2a/README.md) | A2A 入站领域包：入站请求模型与仓储协议。 |
| [`admin/`](./admin/README.md) | 管理端领域包：权限与系统设置的仓储协议。 |
| [`agents/`](./agents/README.md) | Agent 规划、执行、工具装配与交付验收的领域实现。 |
| [`app_config/`](./app_config/README.md) | 应用配置领域包：运行时配置模型与仓储协议。 |
| [`automation/`](./automation/README.md) | 自动化领域包：任务/例程模型、模板渲染与 Webhook 语义过滤。 |
| [`bots/`](./bots/README.md) | Bot 注册表、运行时、路由与预算策略的领域模型与端口。 |
| [`desktop_release/`](./desktop_release/README.md) | 桌面端发布领域包：发布记录模型与仓储协议。 |
| [`drive/`](./drive/README.md) | 文件库领域包：树节点、正文、共享、外链、收藏、配额与权限规则。 |
| [`experiments/`](./experiments/README.md) | 实验分组解析：预算策略 A/B 实验。 |
| [`files/`](./files/README.md) | 文件领域包：模型、仓储端口、交付/媒体协调与展示服务。 |
| [`identity/`](./identity/README.md) | 身份领域包：用户/组织/角色权限（RBAC）/授权审计/OIDC 模型、回调上下文纯函数与用户仓储协议。 |
| [`knowledge/`](./knowledge/README.md) | 知识库领域包：模型、解析、检索策略与仓储协议。 |
| [`memory/`](./memory/README.md) | 用户长期记忆领域包：记忆模型、配置与仓储协议。 |
| [`observability/`](./observability/README.md) | 可观测性领域包：会话指标采集、持久化与调用画像。 |
| [`ports/`](./ports/README.md) | 跨层能力端口：以 Protocol 定义 LLM/沙箱/搜索/存储/任务等能力。 |
| [`projects/`](./projects/README.md) | 项目领域包：项目模型与仓储协议。 |
| [`sessions/`](./sessions/README.md) | 会话领域包：模型、事件、生命周期、上下文、投影与仓储协议。 |
| [`skills/`](./skills/README.md) | 技能领域包：模型、解析校验、提示词缓存、领域服务与仓储协议。 |
| [`status/`](./status/README.md) | 运行状态领域包：健康状态模型。 |
| [`subscription/`](./subscription/README.md) | 订阅域：计划、计划权益与订阅模型、仓储协议与权益解析（不产出权限码）。 |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 跨层能力通过 `app/domain/ports` 的 Protocol 获取；实现由组合根注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../README.md)
