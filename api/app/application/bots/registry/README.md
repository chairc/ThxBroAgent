# bots/registry

Bot 注册表与归属查询

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `BotRegistryService`；函数：`is_admin`、`can_view_bot`、`can_use_bot`、`can_manage_bot`、`can_admin_operate_bot`、`build_shadow_diff` | Bot 注册表只读目录服务（U1）；目录与详情补充属主展示字段 |

## 依赖

- 跨业务域：`errors`
- 领域层：是
- 基础设施：无
- 核心配置：无

## 使用方

`app/application/a2a/service.py`、`app/application/bots/group/service.py`、`app/application/bots/management/service.py`、`app/application/bots/runtime/service.py`、`app/bootstrap/wiring/bots.py`、`app/interfaces/http/bots/bot_routes.py`

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
