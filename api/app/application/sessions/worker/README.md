# sessions/worker

Worker 会话

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `WorkerSessionService`；函数：`build_worker_report` | S1 Coordinator-Worker: Worker派生会话服务 |

## 语言

- `build_worker_report(..., language=None)` 的状态行、交付物清单、未完成提示与会话 ID 按工作语言中英渲染。
- `spawn_worker` 以委派指令经 `resolve_working_language` 解析语言（仅 `REPLY_LANGUAGE_MODE` 开启时），并传递给创建失败/超时摘要、进度心跳与执行错误文案。
- `language=None`（开关关闭）逐字保持改造前中文。

## 依赖

- 跨业务域：`bots`
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/bootstrap/wiring/sessions.py`

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
