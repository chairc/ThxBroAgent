# admin/settings

系统设置覆盖项的读写与公开只读视图

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
service.py
email_service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `SystemSettingsService` | 系统设置覆盖项读写；写权限由调用方路由策略决定（高敏系统设置仍超管专属，资料库默认配额按 `admin.drive.write`） |
| `email_service.py` | `EmailConfigurationService` | SMTP 凭据加密读写与超管已验证邮箱测试邮件 |

## 依赖

- 跨业务域：`errors`
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/bootstrap/wiring/config.py`、`app/interfaces/http/admin/system_settings_routes.py`、`app/interfaces/http/admin/drive_admin_routes.py`（默认配额）

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
