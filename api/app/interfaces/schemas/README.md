# interfaces/schemas

请求/响应 DTO 与事件→SSE 投影 Schema 根。

## 目录结构

```text
schemas/
├── __init__.py  # 包入口
├── authz_audit.py  # 授权审计查询请求/响应模型（平台与组织控制台共用）。
├── base.py  # 统一响应与时间序列化。
├── admin/  # 管理端请求/响应 DTO。
├── app_config/  # 用户端模型配置 DTO（个人模型/聊天选择器）。
├── automation/  # 自动化任务与例程 Schema。
├── bots/  # Bot 注册表 Schema。
├── drive/  # 文件库请求/响应 Schema。
├── identity/  # 认证请求/响应 Schema。
├── knowledge/  # 知识库请求/响应 Schema。
├── memory/  # 用户长期记忆 Schema。
├── projects/  # 项目请求/响应 Schema。
├── sessions/  # 会话/事件/排队/任务账本 Schema 与事件→SSE 映射。
├── skills/  # 技能中心请求/响应 Schema。
└── user_services/  # 用户自建服务 DTO。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `authz_audit.py` | 授权审计分页元数据、事件项与列表响应，以及领域事件 → 响应项、时间归一化辅助函数 |
| `base.py` | 统一响应与时间序列化。 |

## 子包

| 子包 | 职责 |
| --- | --- |
| [`admin/`](./admin/README.md) | 管理端请求/响应 DTO。 |
| [`app_config/`](./app_config/README.md) | 用户端模型配置 DTO（个人模型/聊天选择器）。 |
| [`automation/`](./automation/README.md) | 自动化任务与例程 Schema。 |
| [`bots/`](./bots/README.md) | Bot 注册表 Schema。 |
| [`drive/`](./drive/README.md) | 文件库请求/响应 Schema。 |
| [`identity/`](./identity/README.md) | 认证请求/响应 Schema。 |
| [`knowledge/`](./knowledge/README.md) | 知识库请求/响应 Schema。 |
| [`memory/`](./memory/README.md) | 用户长期记忆 Schema。 |
| [`projects/`](./projects/README.md) | 项目请求/响应 Schema。 |
| [`sessions/`](./sessions/README.md) | 会话/事件/排队/任务账本 Schema 与事件→SSE 映射。 |
| [`skills/`](./skills/README.md) | 技能中心请求/响应 Schema。 |
| [`user_services/`](./user_services/README.md) | 用户自建服务 DTO。 |

## 依赖与边界

- 只定义请求/响应 DTO 与事件→SSE 投影；不得包含 IO、业务决策或数据库访问。
- 字段变更遵循契约只增不改：新增字段可选且有默认值，前端对缺字段降级。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../README.md)
- 上层包：[interfaces/README.md](../README.md)
