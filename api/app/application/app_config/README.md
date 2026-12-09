# app_config

应用运行时配置读写与公开视图

> 目录形态：单服务｜规范：[APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
service.py
catalog/  # 模型目录：官方/个人模型 CRUD、可用列表与探活
usage/  # 模型用量、每日配额与调用审计
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `AppConfigService` | 应用配置应用服务 |
| `catalog/model_catalog_service.py` | `ModelCatalogService` | 模型目录应用服务（官方/个人模型、默认互斥、探活、问题分类模型） |
| `catalog/model_resolver.py` | `TurnModelResolver` | 消息级模型解析与回退 |
| `catalog/base_url_guard.py` | `validate_base_url` | Base URL 私网/回环校验 |
| `usage/model_usage_service.py` | `ModelUsageService` | 配额预检、用量累加与聚合审计 |
| `usage/turn_usage_accumulator.py` | `TurnUsageAccumulator` | 单轮用量累加与统一落库 |

## 依赖

- 跨业务域：`errors`
- 领域层：是
- 基础设施：无
- 核心配置：无

## 使用方

`app/bootstrap/wiring/models.py`、`app/bootstrap/wiring/config.py`、`app/bootstrap/wiring/agents.py`、`app/bootstrap/wiring/skills.py`、`app/bootstrap/wiring/automation.py`、`app/interfaces/http/admin/app_config_routes.py`、`app/interfaces/http/app_config/user_model_routes.py`、`app/application/agents/service.py`、`app/interfaces/http/bots/bot_routes.py`、`app/interfaces/http/identity/auth_routes.py`

## 扩展指引

- 新增用例方法加到 `service.py` 的对应类；请求/响应模型放 `models.py`；文件超过 600 行时按读写与外部调用拆分内部文件，不新建平行服务。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md) 为准。
