# interfaces/schemas/admin

管理端请求/响应 DTO。

## 目录结构

```text
admin/
├── admin.py  # 管理端 HTTP DTO（含超管创建用户请求；响应多由 application/admin/models.py 定义）。
├── app_config.py  # 管理端配置 DTO。
├── drive_quota.py  # 资料库默认配额与用户用量配额 DTO。
├── identity_provider.py  # 第三方登录平台配置 DTO
├── identity.py  # 组织/角色/权限/计划 DTO（重导出 application/admin/models.py）
├── llm_model.py  # 管理端模型目录 DTO（官方/个人模型、探活请求）
├── email_config.py  # SMTP 配置请求与安全响应 DTO
└── system_settings.py  # 系统设置接口模型
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `admin.py` | 管理端 HTTP DTO，含超管创建用户请求。 |
| `app_config.py` | 管理端配置 DTO。 |
| `drive_quota.py` | 资料库配额 DTO（默认配额读写、用户用量/配额列表含可选 `pagination`、单用户配额设置、重算）。 |
| `identity_provider.py` | 第三方登录平台配置 DTO（secret 只写不读） |
| `identity.py` | 组织/角色/权限/计划请求与响应 DTO 的统一出口（实体定义在 `application/admin/models.py`） |
| `llm_model.py` | 管理端模型目录 DTO（列表项、创建更新请求、探活请求、问题分类模型响应，密钥仅回提示串；模型列表与用量响应含可选 `pagination`，模型列表含全量口径 `unhealthy_count`）。 |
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
