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
| `stream.py` | `ChatEventStreamMixin` | 聊天事件流 mixin：任务输出流消费、断连补发与跨副本任务可见性宽限 |
| `wait.py` | `ChatTaskWaitMixin` | 聊天等待 mixin：任务创建/SSE 重连期间的就绪轮询与软警告心跳 |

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
