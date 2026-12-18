# infrastructure/persistence

持久化适配根：ORM 基类、模型注册与 Unit of Work。

## 目录结构

```text
persistence/
├── __init__.py  # 包入口
├── base.py  # SQLAlchemy 声明基类。
├── models_registry.py  # ORM 模型注册入口。
├── uow.py  # Unit of Work DB 实现。
├── a2a/  # A2A 入站与服务配置持久化适配：ORM 模型与仓储实现。
├── admin/  # 管理端权限与系统设置持久化适配：ORM 模型与仓储实现。
├── agents/  # Agent 工具审计持久化适配：ORM 模型与仓储实现。
├── app_config/  # 应用配置与 MCP 服务持久化适配：ORM 模型与仓储实现。
├── automation/  # 自动化任务持久化适配：ORM 模型与仓储实现。
├── bots/  # Bot 注册表持久化适配：ORM 模型与仓储实现。
├── desktop_release/  # 桌面端发布记录持久化适配：ORM 模型与仓储实现。
├── drive/  # 文件库持久化适配：ORM 模型与仓储实现。
├── files/  # 文件持久化适配：ORM 模型与仓储实现。
├── identity/  # 用户/组织/角色权限/授权审计持久化适配：ORM 模型与仓储实现。
├── knowledge/  # 知识库持久化适配：ORM 模型与仓储实现。
├── memory/  # 用户长期记忆持久化适配：ORM 模型与仓储实现。
├── projects/  # 项目持久化适配：ORM 模型与仓储实现。
├── sessions/  # 会话与事件持久化适配：ORM 模型与仓储实现。
├── skills/  # 技能与技能中心持久化适配：ORM 模型与仓储实现。
└── subscription/  # 订阅计划与订阅持久化适配：ORM 模型与仓储实现。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `base.py` | SQLAlchemy 声明基类。 |
| `models_registry.py` | ORM 模型注册入口。 |
| `uow.py` | Unit of Work DB 实现，聚合用户、组织、角色权限、订阅等事务仓储；退出时无异常则提交、有异常则回滚，提交失败会记录日志并向上抛出而非静默返回成功（取消场景除外）。 |

## 子包

| 子包 | 职责 |
| --- | --- |
| [`a2a/`](./a2a/README.md) | A2A 入站与服务配置持久化适配：ORM 模型与仓储实现。 |
| [`admin/`](./admin/README.md) | 管理端权限与系统设置持久化适配：ORM 模型与仓储实现。 |
| [`agents/`](./agents/README.md) | Agent 工具审计持久化适配：ORM 模型与仓储实现。 |
| [`app_config/`](./app_config/README.md) | 应用配置与 MCP 服务持久化适配：ORM 模型与仓储实现。 |
| [`automation/`](./automation/README.md) | 自动化任务持久化适配：ORM 模型与仓储实现。 |
| [`bots/`](./bots/README.md) | Bot 注册表持久化适配：ORM 模型与仓储实现。 |
| [`desktop_release/`](./desktop_release/README.md) | 桌面端发布记录持久化适配：ORM 模型与仓储实现。 |
| [`drive/`](./drive/README.md) | 文件库持久化适配：ORM 模型与仓储实现。 |
| [`files/`](./files/README.md) | 文件持久化适配：ORM 模型与仓储实现。 |
| [`identity/`](./identity/README.md) | 用户/组织/角色权限/授权审计持久化适配：ORM 模型与仓储实现。 |
| [`knowledge/`](./knowledge/README.md) | 知识库持久化适配：ORM 模型与仓储实现。 |
| [`memory/`](./memory/README.md) | 用户长期记忆持久化适配：ORM 模型与仓储实现。 |
| [`projects/`](./projects/README.md) | 项目持久化适配：ORM 模型与仓储实现。 |
| [`sessions/`](./sessions/README.md) | 会话与事件持久化适配：ORM 模型与仓储实现。 |
| [`skills/`](./skills/README.md) | 技能与技能中心持久化适配：ORM 模型与仓储实现。 |
| [`subscription/`](./subscription/README.md) | 订阅计划与订阅持久化适配：ORM 模型与仓储实现。 |

## 依赖与边界

- 实现 `domain/<业务域>/repositories/` 的仓储协议；ORM 模型仅在本层使用。
- 不得 import `interfaces` / `application` / `bootstrap`；跨域查询经 UoW 或仓储组合。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../README.md)
- 上层包：[infrastructure/README.md](../README.md)

`uow.py` 向会话仓储传递已删会话的文件编号存储端口。
