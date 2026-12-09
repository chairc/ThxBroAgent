# interfaces/http/app_config

用户端应用配置路由：聊天可用模型目录与「我的模型」自助管理。

## 目录结构

```text
app_config/
├── __init__.py  # 包入口
├── guards.py  # 模型目录开关守卫（关闭时 404）
└── user_model_routes.py  # 用户端模型配置路由
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `guards.py` | `require_model_catalog_enabled`：`MODEL_CATALOG_ENABLED=off` 时按接口不存在处理。 |
| `user_model_routes.py` | `/app-config/chat-models`、`/app-config/my-models*`，归属强制当前用户、响应不含密钥。 |

## 依赖与边界

- 只做协议转换，业务规则在 `application/app_config/catalog`。
- 不得直接访问数据库；经 `bootstrap/wiring/models.py` 注入应用服务。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[interfaces/http/README.md](../README.md)
- 应用服务：[application/app_config/catalog/README.md](../../../application/app_config/catalog/README.md)
