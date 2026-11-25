# bots

Bot 注册、管理、运行时配置与群聊编排

> 目录形态：能力型（无门面）｜规范：[APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
backfill/
    __init__.py
    service.py
group/
    __init__.py
    service.py
management/
    __init__.py
    service.py
registry/
    __init__.py
    service.py
runtime/
    __init__.py
    service.py
```

## 模块与入口

- `backfill/`：历史 Bot 数据回填
- `group/`：Bot 群聊编排
- `management/`：Bot 增删改与版本管理
- `registry/`：Bot 注册表与归属查询
- `runtime/`：Bot 运行时配置与会话装配

## 依赖

- 跨业务域：`errors`、`sessions`
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/application/a2a/service.py`、`app/application/agents/context/bot.py`、`app/application/agents/task/factory.py`、`app/application/sessions/worker/service.py`、`app/bootstrap/wiring/bots.py`、`app/interfaces/http/bots/bot_routes.py`

## 扩展指引

- 各能力子包主类即对外契约；只有出现跨能力编排时才引入 `service.py` 门面，不要新增只做转发的门面。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md) 为准。
