# sessions/lifecycle

会话生命周期

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `SessionService` | 会话应用服务 |

## 依赖

- 跨业务域：`errors`
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/application/automation/scheduling/executor.py`、`app/application/bots/group/service.py`、`app/application/bots/runtime/service.py`、`app/bootstrap/wiring/sessions.py`、`app/interfaces/http/sessions/_session_common.py`、`app/interfaces/http/sessions/chat_routes.py`、`app/interfaces/http/sessions/session_file_routes.py`、`app/interfaces/http/sessions/session_routes.py`、`app/interfaces/http/sessions/session_shell_routes.py`、`app/interfaces/http/sessions/session_vnc_routes.py`

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
