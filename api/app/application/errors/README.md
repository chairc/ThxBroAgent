# errors

应用层业务异常类型，供各层统一捕获与映射

> 目录形态：横切模块｜规范：[APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
exceptions.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `exceptions.py` | `AppException`、`BadRequestError`、`ForbiddenError`、`BotUnavailableError`、`AssetDeletionBlockedError`、`TooManyRequestsError`、`PayloadTooLargeError`(413)、`ModelNotConfiguredError`(46001)、`ModelNotAccessibleError`(46003)、`ModelQuotaExceededError`(46002)、`ServiceUnavailableError`；再导出领域层的 `NotFoundError`、`ValidationError`、`ServerRequestsError` | 应用层异常定义 |

## 依赖

- 跨业务域：无
- 领域层：`app.domain.errors`（`NotFoundError` / `ValidationError` / `ServerRequestsError` 由领域层定义，此处仅再导出）
- 基础设施：无
- 核心配置：无

## 使用方

`app/application/a2a/service.py`、`app/application/admin/services/a2a_admin_service.py`、`app/application/admin/services/asset_admin_service.py`、`app/application/admin/services/mcp_admin_service.py`、`app/application/admin/services/permission_admin_service.py`、`app/application/admin/services/usage_admin_service.py`、`app/application/admin/services/user_admin_service.py`、`app/application/admin/settings/service.py`、`app/application/agents/chat/pipeline.py`、`app/application/agents/context/bot.py`、`app/application/agents/task/launcher.py`、`app/application/app_config/service.py`等

## 扩展指引

- 新增异常类型加到 `exceptions.py`，保持可被接口层统一映射；跨层通用异常（未找到 / 校验失败 / 服务端失败）放 `app.domain.errors`；不要在此放业务逻辑。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md) 为准。
