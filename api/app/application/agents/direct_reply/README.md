# agents/direct_reply

简单问答直答路径

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
runner.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `runner.py` | `DirectReplyRunner` | 简单问题直答任务运行器 |

## 依赖

- 跨业务域：无
- 领域层：是
- 基础设施：无
- 核心配置：是

## 回复语言

`_generate_reply` 按用户消息判定工作语言：中文走中文提示词，其余语言走英文提示词并注入语言块；兜底文案按语言返回。`REPLY_LANGUAGE_MODE=off` 时固定中文提示词、不注入语言块，与改造前一致。

“正在思考”心跳在读取到本轮用户消息后按同一语言渲染（`status_text("direct_reply_waiting", ...)`），并携带 `is_heartbeat=true` 供前端过滤。

直答失败事件（`AI回复失败: ...`）按会话工作语言经 `pick_localized` 输出中英；`REPLY_LANGUAGE_MODE=off` 时保持中文原文。

## 使用方

`app/application/agents/chat/pipeline.py`、`app/application/agents/task/factory.py`

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
