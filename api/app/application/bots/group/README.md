# bots/group

Bot 群聊编排

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `GroupMemberView`、`GroupTurn`、`BotGroupService`；函数：`build_group_bot_router`、`build_group_persona_block`、`load_group_member_views`、`build_shared_context_block`、`load_group_shared_context`、`load_group_shared_context_for_session` | U4 群聊与协调者编排服务 |

## 依赖

- 跨业务域：`errors`、`sessions`
- 领域层：是
- 基础设施：无
- 核心配置：无

## 使用方

`app/application/agents/context/bot.py`、`app/application/agents/task/factory.py`、`app/application/sessions/worker/service.py`、`app/bootstrap/wiring/bots.py`、`app/interfaces/http/bots/bot_routes.py`

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
