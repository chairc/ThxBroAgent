# sessions

会话生命周期、派生、召回、唤醒、任务台账与 Worker 会话

> 目录形态：能力型（无门面）｜规范：[APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
fork/
    __init__.py
    service.py
ledger/
    __init__.py
    service.py
lifecycle/
    __init__.py
    service.py
models.py
recall/
    __init__.py
    service.py
wake/
    __init__.py
    service.py
worker/
    __init__.py
    service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `models.py` | `ListSessionItem` | 会话域应用层模型（被 interfaces/schemas/sessions/session.py 重导出） |

- `fork/`：会话派生
- `ledger/`：任务台账
- `lifecycle/`：会话生命周期
- `recall/`：会话召回
- `wake/`：会话唤醒
- `worker/`：Worker 会话

## 依赖

- 跨业务域：`agents`、`bots`、`errors`
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/application/admin/models.py`、`app/application/agents/task/factory.py`、`app/application/automation/events/dispatch.py`、`app/application/automation/scheduling/executor.py`、`app/application/bots/group/service.py`、`app/application/bots/runtime/service.py`、`app/bootstrap/wiring/sessions.py`、`app/domain/agents/tools/session_recall.py`、`app/interfaces/http/sandbox/sandbox_callback_routes.py`、`app/interfaces/http/sessions/_session_common.py`、`app/interfaces/http/sessions/chat_routes.py`、`app/interfaces/http/sessions/session_file_routes.py`等

## 扩展指引

- 各能力子包主类即对外契约；只有出现跨能力编排时才引入 `service.py` 门面，不要新增只做转发的门面。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md) 为准。
