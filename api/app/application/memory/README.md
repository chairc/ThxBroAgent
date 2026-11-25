# memory

用户记忆读写与记忆抽取

> 目录形态：能力型（无门面）｜规范：[APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
extraction/
    __init__.py
    service.py
user/
    __init__.py
    service.py
```

## 模块与入口

- `extraction/`：记忆抽取
- `user/`：用户记忆读写

## 依赖

- 跨业务域：`skills`
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/application/agents/task/factory.py`、`app/bootstrap/wiring/memory.py`、`app/domain/agents/tools/user_memory.py`、`app/domain/sessions/lifecycle/session_lifecycle_guard.py`、`app/interfaces/http/memory/memory_routes.py`

## 扩展指引

- 各能力子包主类即对外契约；只有出现跨能力编排时才引入 `service.py` 门面，不要新增只做转发的门面。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md) 为准。
