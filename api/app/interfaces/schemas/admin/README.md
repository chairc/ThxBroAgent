# interfaces/schemas/admin

管理端请求/响应 DTO。

## 目录结构

```text
admin/
├── __init__.py  # 包入口
├── admin.py  # 管理端 HTTP DTO（定义在 application/admin/models.py，此处重导出供路由使用）。
├── app_config.py  # 管理端配置 DTO。
├── identity_provider.py  # 第三方登录平台配置 DTO
├── email_config.py  # SMTP 配置请求与安全响应 DTO
└── system_settings.py  # 系统设置接口模型
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `admin.py` | 管理端 HTTP DTO（定义在 application/admin/models.py，此处重导出供路由使用）。 |
| `app_config.py` | 管理端配置 DTO。 |
| `identity_provider.py` | 第三方登录平台配置 DTO（secret 只写不读） |
| `email_config.py` | SMTP 配置请求与不含密码的安全响应模型 |
| `system_settings.py` | 系统设置接口模型 |

## 依赖与边界

- 只定义请求/响应 DTO 与事件→SSE 投影；不得包含 IO、业务决策或数据库访问。
- 字段变更遵循契约只增不改：新增字段可选且有默认值，前端对缺字段降级。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[interfaces/schemas/README.md](../README.md)
