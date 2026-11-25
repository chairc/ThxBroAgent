# memory/user

用户记忆读写

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `UserMemoryService`；函数：`resolve_session_scope` | 用户长期记忆应用服务(L2, 双形态升级方案轨道三M1) |

## 依赖

- 跨业务域：无
- 领域层：是
- 基础设施：无
- 核心配置：无

## 使用方

`app/application/agents/task/factory.py`、`app/application/memory/extraction/service.py`、`app/bootstrap/wiring/memory.py`、`app/domain/agents/tools/user_memory.py`、`app/interfaces/http/memory/memory_routes.py`

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
