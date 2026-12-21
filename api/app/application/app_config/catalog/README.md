# application/app_config/catalog

模型目录应用服务：官方与个人模型共用一套 CRUD，默认互斥、可用列表与探活。

## 目录结构

```text
catalog/
├── __init__.py  # 包入口
├── base_url_guard.py  # Base URL 私网/回环/链路本地校验
├── model_catalog_service.py  # 模型目录应用服务
├── model_health_service.py  # 官方模型健康巡检与状态回写
└── model_resolver.py  # 消息级模型解析(归属/健康校验、实例缓存、默认顺序)
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `base_url_guard.py` | `validate_base_url` / `UnsafeBaseURLError` | 默认拒绝私网地址，`MODEL_ALLOW_PRIVATE_BASE_URL=true` 放开。 |
| `model_catalog_service.py` | `ModelCatalogService` | 官方/个人模型 CRUD、默认互斥、启停、聊天可用模型组装与探活；`params` 经 `MODEL_PARAM_KEYS` 白名单校验（含 `credit_multiplier`、`cached_token_weight` 0~1）；`derived_role` 角色记录从问答列表排除，问题分类模型经 `get/save/delete_classification_model` 单独管理（固定 fast + 关闭思考 + low）。 |
| `model_health_service.py` | `ModelHealthService` | 巡检启用的官方模型并回写健康状态：连续 2 次失败才置 `unhealthy`，成功即恢复；顺带清理过期调用审计。 |
| `model_resolver.py` | `TurnModelResolver` / `ResolvedTurnModel` | 按消息级 `model_id` 解析 LLM、上下文窗口、视觉能力、积分倍率与模型级缓存权重；显式指定不可用抛 46003，无可用模型抛 46001，不做隐式换模型。 |

## 依赖

- 跨业务域：`errors`
- 领域层：是（`LLMModel`、`IUnitOfWork`）
- 基础设施：经 UoW 端口注入，不直接依赖实现

## 扩展指引

- 新增查询/写入能力加到 `ModelCatalogService`；参数白名单在 `MODEL_PARAM_KEYS` 统一维护。
- 不新增平行服务或第二套权限判断，归属校验沿用 `_get_owned_personal`。

## 相关

- 上层包：[application/app_config/README.md](../README.md)
- 领域端口：[domain/app_config/repositories/README.md](../../../domain/app_config/repositories/README.md)
