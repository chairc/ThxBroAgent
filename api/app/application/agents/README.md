# agents

会话级 Agent 编排：会话锁、任务创建与恢复、上下文与工具装配、事件流

> 目录形态：流程型｜规范：[APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
chat/
    __init__.py
    pipeline.py
    stream.py
    wait.py
context/
    __init__.py
    bot.py
    tools.py
direct_reply/
    __init__.py
    runner.py
lifecycle/
    __init__.py
    sandbox.py
    session.py
queued_execution/
    __init__.py
    service.py
runtime/
    __init__.py
    coordination.py
    shared.py
service.py
task/
    __init__.py
    factory.py
    launcher.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `AgentService` | Agent 会话应用服务 |

`task/factory.py` 与 `context/tools.py` 在未配置官方部署模型时以本轮个人模型兜底意图分类、浏览器摘要与检索重排；无任何可用模型时在任务创建阶段抛 46001 业务错误，由聊天管线以错误事件返回。

- `chat/`：聊天轮次管线、任务等待与事件流
- `context/`：Bot 上下文与工具装配
- `direct_reply/`：简单问答直答路径
- `lifecycle/`：会话与沙箱生命周期
- `queued_execution/`：同会话排队执行
- `runtime/`：运行时共享状态与跨轮协调
- `task/`：任务工厂与任务启动

## 依赖

- 跨业务域：`bots`、`errors`、`memory`、`sessions`、`skills`
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/application/automation/scheduling/executor.py`、`app/application/sessions/wake/service.py`、`app/bootstrap/wiring/agents.py`、`app/bootstrap/wiring/queue.py`、`app/interfaces/http/sessions/chat_routes.py`、`app/interfaces/http/sessions/session_queue_routes.py`、`app/interfaces/http/sessions/session_routes.py`

## 扩展指引

- 新增阶段 → 新建阶段子包并把 mixin 加入 `service.py` 的基类列表；跨阶段共享状态统一在 `runtime/shared.py` 声明并注释归属。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md) 为准。
