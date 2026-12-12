# agents/runtime

运行时共享状态与跨轮协调

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
coordination.py
shared.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `coordination.py` | `SessionCoordinationMixin` | 会话协调 mixin：排队派发入口、会话级预算/共享上下文登记与轮次作用域 |
| `shared.py` | `RuntimeStateMixin` | Agent 运行时共享层：常量、模块级工具函数与会话级运行时状态；软警告心跳文案统一由 `app.domain.agents.language.status_text()` 提供 |

## 依赖

- 跨业务域：无
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/application/agents/chat/pipeline.py`、`app/application/agents/chat/stream.py`、`app/application/agents/chat/wait.py`、`app/application/agents/lifecycle/session.py`、`app/application/agents/service.py`、`app/application/agents/task/factory.py`、`app/application/agents/task/launcher.py`

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。

`shared.py` 的本地会话锁也遵守派发等待期限，超时返回 False，原持有者继续持锁。
