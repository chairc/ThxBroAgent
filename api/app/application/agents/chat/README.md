# agents/chat

聊天轮次管线、任务等待与事件流

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
pipeline.py
stream.py
wait.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `pipeline.py` | `ChatPipelineMixin` | 聊天管线 mixin：一轮会话的锁获取、任务创建等待、输出流转发与收尾 |
| `stream.py` | `ChatEventStreamMixin` | 聊天事件流 mixin：任务输出流消费（非法/空续传游标回退 `0-0` 从流头回放）、断连补发与跨副本任务可见性宽限 |
| `wait.py` | `ChatTaskWaitMixin` | 聊天等待 mixin：任务创建/SSE 重连期间的就绪轮询与软警告心跳 |

## 软警告文案

- 等待/执行期心跳文案经 `app.domain.agents.language.status_text()` 按会话工作语言渲染：`prepare_env`（创建/重连等待）、`task_running`（60 秒无事件）。`REPLY_LANGUAGE_MODE=off` 时固定中文原文。
- 心跳事件携带结构化 `is_heartbeat=true`，前端不依赖文案前缀过滤；`wait.py`/`stream.py` 的语言判定复用 `resolve_session_working_language`（续接消息回溯会话历史）。
- 本轮错误文案同样按会话工作语言渲染：`SESSION_BUSY`、无事件兜底错误、`TASK_TIMEOUT`（错误正文、`user_message` 与失败卡片 `hint`）。`pipeline.py`/`stream.py` 通过 `pick_localized` 输出中英，语言由会话消息解析。

## 依赖

- 跨业务域：`errors`
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/application/agents/service.py`

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。

`pipeline.py` 仅在受理后写入本轮偏好。只读重连不入队，忙碌新消息统一返回排队回执或 SESSION_BUSY，回放冲突交给调度器处理。
